"""Chronos-2 fine-tuned with LoRA on our weekly AMIS panel (notebook 04d), optionally with past weather as covariates.

Why Chronos-2: in chronos-forecasting 3.0.0, `Chronos3Pipeline.fit` raises "Fine-tuning Chronos-3 is not supported";
`Chronos2Pipeline.fit` supports full and LoRA fine-tuning and covariates.

LoRA (low-rank adaptation): the pretrained weights stay frozen; small rank-r matrices are trained next to the
attention projections and the output layer (the library's default targets, recorded below). Only the adapter
(a few MB) is saved and it is applied to the PINNED base checkpoint when loaded.

Leakage rules (CLAUDE.md rule 7):
- evaluation (notebook 04d): ONE fine-tune on the weekly prices up to and including the first walk-forward origin
  (2023-01-04, `C.FIRST_ORIGIN`); every test origin is on or after it, so no target the model is scored on was seen
  in training. The context at each origin is the series' own history up to that origin (as for the zero-shot
  models). The adapter is not refitted per fold: later folds are scored with a model that knows less, which can only
  make the result look worse, never better;
- weather enters only as PAST covariates (the weeks of the context). Future weather is never given: at forecast time
  it is unknown;
- final fit (notebook 05, only if the model passes the promotion gate): fine-tuned on everything up to the last
  complete week of the snapshot, like every other model's final fit.
"""

from __future__ import annotations

import importlib.util
import json
from dataclasses import dataclass
from pathlib import Path
from typing import Any, Callable

import numpy as np
import pandas as pd

from pipelines.forecasting import config as C
from pipelines.forecasting.models import foundation as F
from pipelines.forecasting.splits import Fold

BASE = "chronos2"                                   # foundation.MODELS entry: amazon/chronos-2
VARIANTS: dict[str, dict[str, Any]] = {
    "chronos2_lora": {"weather": False},
    "chronos2_lora_wx": {"weather": True},
    # v2 (notebook 04g, 2026-12-12): lessons from 04d - train on every in-scope series from 2015 (daily AMIS era is
    # more like today than the 2008-2018 Wednesday sample), aim the loss at the served horizons (1-4 weeks + an anchor
    # up to 4 weeks old = 8 steps), and pick the best checkpoint on a held-out validation block (the last 8 weeks
    # before the cutoff) instead of always keeping the last step - 04d over-fitted (80 % ranges held only 72-78 %).
    "chronos2_lora_v2": {"weather": False, "train_from": "2015-01-01", "prediction_length": 8,
                         "validation_weeks": 8, "num_steps": 800, "eval_steps": 100},
}
WEATHER_VARS = ("temp_mean_c", "precip_mm")         # weekly mean temperature, weekly rainfall (data.weekly_weather)
# longest step ever needed: an anchor up to MAX_ANCHOR_AGE_WEEKS old + the longest evaluated horizon
PREDICTION_LENGTH = max(C.EVALUATED_HORIZONS) + C.MAX_ANCHOR_AGE_WEEKS
# the library's own LoRA defaults, written out so every run records exactly what was trained
LORA = {"r": 8, "lora_alpha": 16, "target_modules": ["self_attention.q", "self_attention.v", "self_attention.k",
                                                     "self_attention.o", "output_patch_embedding.output_layer"]}
# learning rate as recommended by the library for LoRA (1e-5); steps / batch = library defaults
TRAINING = {"learning_rate": 1e-5, "num_steps": 1000, "batch_size": 256, "context_length": F.CONTEXT_WEEKS}
QUICK_TRAINING = {**TRAINING, "num_steps": 10, "batch_size": 16}
MIN_TRAIN_WEEKS = 2 * PREDICTION_LENGTH            # a series needs at least this many observed weeks to be trained on


def prediction_length(model: str) -> int:
    return int(VARIANTS[model].get("prediction_length", PREDICTION_LENGTH))


def training_settings(model: str, quick: bool = False) -> dict[str, Any]:
    t = dict(QUICK_TRAINING if quick else TRAINING)
    if not quick and "num_steps" in VARIANTS[model]:
        t["num_steps"] = int(VARIANTS[model]["num_steps"])
    return t


def is_finetuned(model: str) -> bool:
    return model in VARIANTS


def city_of(series: str) -> str:
    return C.split_series_id(series)[1].removesuffix(C.MARKET_SUFFIX)


def weather_features(model: str) -> list[str]:
    """Names recorded in the model metadata; the `wx_` prefix tells the ML service to load weather."""
    return [f"wx_{v}" for v in WEATHER_VARS] if VARIANTS[model]["weather"] else []


def _covariates(wweather: pd.DataFrame | None, series: str, dates: pd.DatetimeIndex) -> dict[str, np.ndarray]:
    """Weather of the series' city on exactly `dates` (the weeks of its context): past values only."""
    if wweather is None:
        raise ValueError("this variant needs weekly weather (wweather), none was given")
    city = city_of(series)
    return {v: wweather[(city, v)].reindex(dates).to_numpy(dtype="float32") for v in WEATHER_VARS}


def _entry(values: np.ndarray, dates: pd.DatetimeIndex, series: str, weather: bool,
           wweather: pd.DataFrame | None) -> dict[str, Any]:
    item: dict[str, Any] = {"target": values.astype("float32")}
    if weather:
        item["past_covariates"] = _covariates(wweather, series, dates)
    return item


def training_inputs(wide: pd.DataFrame, cutoff: pd.Timestamp, weather: bool = False,
                    wweather: pd.DataFrame | None = None, train_from: str | None = None,
                    min_weeks: int = MIN_TRAIN_WEEKS) -> tuple[list[dict[str, Any]], list[str]]:
    """One input per series: its weekly prices from `train_from` (default: the start) up to and including `cutoff`
    (leading weeks before the first price removed; gaps stay NaN = missing). Series with fewer than `min_weeks`
    observed weeks are left out."""
    inputs, used = [], []
    for sid in wide.columns:
        s = wide[sid].loc[pd.Timestamp(train_from) if train_from else None:cutoff]
        first = s.first_valid_index()
        if first is None:
            continue
        s = s.loc[first:]
        if int(s.notna().sum()) < min_weeks:
            continue
        inputs.append(_entry(s.to_numpy(dtype="float64"), s.index, sid, weather, wweather))
        used.append(sid)
    return inputs, used


def require_peft() -> None:
    # chronos falls back to FULL fine-tuning with only a warning when peft is missing; we want LoRA or nothing
    if importlib.util.find_spec("peft") is None:
        raise RuntimeError("peft is not installed: LoRA fine-tuning would silently become full fine-tuning. "
                           "Install it (pip install peft / uv sync --group dl).")


@dataclass
class FineTuneResult:
    pipeline: Any
    series: list[str]
    cutoff: pd.Timestamp
    training: dict[str, Any]
    losses: list[dict[str, float]]
    validation: dict[str, Any] | None
    trainable_parameters: int | None
    total_parameters: int | None
    seconds: float


def finetune(model: str, wide: pd.DataFrame, cutoff: pd.Timestamp, wweather: pd.DataFrame | None = None,
             revision: str | None = None, device: str | None = None, quick: bool = False,
             work_dir: str | Path = "chronos2-finetune") -> FineTuneResult:
    """LoRA fine-tune of the pinned Chronos-2 checkpoint on every series' prices up to `cutoff`.

    Variants with `validation_weeks` hold out the last weeks before `cutoff`: the model trains on prices up to
    cutoff - validation_weeks, is scored every `eval_steps` on forecasting those held-out weeks, and the best
    checkpoint is kept. Everything used is <= cutoff, so the evaluation stays leak-free."""
    import time

    import torch
    from chronos import Chronos2Pipeline
    from transformers import TrainerCallback

    require_peft()
    device = device or ("cuda" if torch.cuda.is_available() else "cpu")
    spec = VARIANTS[model]
    weather = spec["weather"]
    plen = prediction_length(model)
    min_weeks = 2 * plen
    val_weeks = int(spec.get("validation_weeks", 0))
    train_cut = cutoff - pd.Timedelta(weeks=val_weeks) if val_weeks else cutoff
    inputs, used = training_inputs(wide, train_cut, weather, wweather, spec.get("train_from"), min_weeks)
    if not inputs:
        raise ValueError(f"no series has {min_weeks} observed weeks up to {train_cut.date()}")
    validation = None
    extra: dict[str, Any] = {}
    if val_weeks:
        val_inputs, val_used = training_inputs(wide, cutoff, weather, wweather, spec.get("train_from"), min_weeks)
        # only series with a price in the held-out block say anything about it
        keep = [i for i, sid in enumerate(val_used) if wide[sid].loc[train_cut:cutoff].iloc[1:].notna().any()]
        val_inputs = [val_inputs[i] for i in keep]
        validation = {"weeks": val_weeks, "train_until": str(train_cut.date()), "series": len(val_inputs)}
        eval_steps = 5 if quick else int(spec.get("eval_steps", 100))
        extra = {"validation_inputs": val_inputs, "eval_steps": eval_steps, "save_steps": eval_steps}
    training = training_settings(model, quick)

    losses: list[dict[str, float]] = []

    class _LossLog(TrainerCallback):
        def on_log(self, args, state, control, logs=None, **kwargs):
            if logs and "loss" in logs:
                losses.append({"step": int(state.global_step), "loss": float(logs["loss"])})
            if logs and "eval_loss" in logs:
                losses.append({"step": int(state.global_step), "eval_loss": float(logs["eval_loss"])})

    t0 = time.time()
    base = Chronos2Pipeline.from_pretrained(F.MODELS[BASE]["repo"], revision=revision, device_map=device,
                                            dtype=torch.float32)
    tuned = base.fit(inputs, prediction_length=plen, finetune_mode="lora", lora_config=dict(LORA),
                     context_length=training["context_length"], learning_rate=training["learning_rate"],
                     num_steps=training["num_steps"], batch_size=training["batch_size"],
                     output_dir=str(Path(work_dir) / model), callbacks=[_LossLog()], remove_printer_callback=True,
                     logging_steps=max(1, training["num_steps"] // 20), report_to="none", **extra)
    # the library returns the model still in TRAINING mode: dropout stays on and every forecast call gives a
    # different answer (observed: 33 PKR/kg apart on identical input). Inference must run in eval mode.
    tuned.model.eval()
    peft_cfg = getattr(tuned.model, "peft_config", None)
    if not peft_cfg:
        raise RuntimeError("the fine-tuned model has no LoRA adapter (peft_config missing): not a LoRA run")
    trainable = total = None
    if hasattr(tuned.model, "get_nb_trainable_parameters"):
        trainable, total = (int(x) for x in tuned.model.get_nb_trainable_parameters())
    if validation is not None:
        evals = [l for l in losses if "eval_loss" in l]
        if evals:
            best = min(evals, key=lambda l: l["eval_loss"])
            validation.update(best_step=best["step"], best_eval_loss=best["eval_loss"],
                              last_eval_loss=evals[-1]["eval_loss"])
    return FineTuneResult(tuned, used, pd.Timestamp(cutoff), training, losses, validation, trainable, total,
                          round(time.time() - t0, 1))


# ------------------------------------------------------------------------------------------- forecasting

@dataclass
class _Job:
    series: str
    origin: pd.Timestamp
    lag: int
    item: dict[str, Any]


def _jobs(wide: pd.DataFrame, origin: pd.Timestamp, weather: bool, wweather: pd.DataFrame | None,
          context_weeks: int) -> list[_Job]:
    jobs = []
    for sid in wide.columns:
        got = F.context_at(wide[sid], origin, context_weeks)
        if got is None:
            continue
        values, lag = got
        past = wide[sid].loc[:origin]
        end = len(past) - lag                            # context ends at the last observation (lag weeks before)
        dates = past.index[end - len(values):end]
        jobs.append(_Job(sid, origin, lag, _entry(values, dates, sid, weather, wweather)))
    return jobs


Predict = Callable[[list[dict[str, Any]], int], np.ndarray]


def make_predict(pipe, batch_size: int = 256) -> Predict:
    """items (dicts with `target` [+ `past_covariates`]) -> quantiles (n, steps, len(QUANTILES)).
    cross_learning=False: every series is forecast on its own (no information shared across a batch)."""
    import torch

    pipe.model.eval()                                # no dropout: the same input must give the same forecast

    def predict(items: list[dict[str, Any]], steps: int) -> np.ndarray:
        q, _ = pipe.predict_quantiles([{k: (torch.tensor(v) if k == "target" else v) for k, v in it.items()}
                                       for it in items], prediction_length=steps,
                                      quantile_levels=list(F.QUANTILES), batch_size=batch_size, cross_learning=False)
        return np.stack([np.asarray(t.float().cpu()).reshape(steps, len(F.QUANTILES)) for t in q])

    return predict


def forecast_origin(predict: Predict, wide: pd.DataFrame, origin: pd.Timestamp, horizons, weather: bool,
                    wweather: pd.DataFrame | None = None, context_weeks: int = F.CONTEXT_WEEKS) -> pd.DataFrame:
    cols = ["series", "origin", "horizon"] + [f"q{int(q * 100)}" for q in F.QUANTILES]
    jobs = _jobs(wide, origin, weather, wweather, context_weeks)
    if not jobs:
        return pd.DataFrame(columns=cols)
    steps = max(horizons) + max(j.lag for j in jobs)
    q = predict([j.item for j in jobs], steps)
    rows = [[j.series, j.origin, h, *map(float, qj[j.lag + h - 1])] for j, qj in zip(jobs, q) for h in horizons]
    return pd.DataFrame(rows, columns=cols)


def walk_forward_finetuned(predict: Predict, wide: pd.DataFrame, folds: list[Fold], weather: bool,
                           wweather: pd.DataFrame | None = None, horizons=C.EVALUATED_HORIZONS,
                           progress: Callable[[int, int], None] | None = None) -> pd.DataFrame:
    """Forecasts for every test origin of every fold, one predictor call per origin (as for the zero-shot models)."""
    parts = []
    for n, fold in enumerate(folds):
        for origin in fold.test_origins:
            parts.append(forecast_origin(predict, wide, origin, horizons, weather, wweather))
        if progress:
            progress(n + 1, len(folds))
    return pd.concat(parts, ignore_index=True)


# ------------------------------------------------------------------------------------------- rolling (yearly) adapters

def yearly_cutoffs(folds: list[Fold]) -> list[pd.Timestamp]:
    """The refit date of the first fold of every calendar year: one adapter per year (notebook 04g)."""
    firsts: dict[int, pd.Timestamp] = {}
    for f in folds:
        firsts.setdefault(f.start.year, f.start)
    return sorted(firsts.values())


def folds_of(folds: list[Fold], cutoffs: list[pd.Timestamp], k: int) -> list[Fold]:
    """The folds scored with adapter k: refit date in [cutoff k, cutoff k+1). Each is AFTER the adapter's cutoff, so
    no scored target was seen in its training (leak-free); later folds of a year use an adapter that knows less."""
    end = cutoffs[k + 1] if k + 1 < len(cutoffs) else None
    out = [f for f in folds if f.start >= cutoffs[k] and (end is None or f.start < end)]
    assert all(min(f.test_origins) >= cutoffs[k] for f in out)
    return out


# ------------------------------------------------------------------------------------------- save / load

ADAPTER_DIR = "lora_adapter"


def save(result: FineTuneResult, directory: str | Path, model: str, revision: str | None) -> dict:
    """Adapter files + foundation_config.json (what to load and how it was trained)."""
    d = Path(directory)
    d.mkdir(parents=True, exist_ok=True)
    result.pipeline.model.save_pretrained(str(d / ADAPTER_DIR))
    cfg = {"model": model, "library": "chronos", "base": BASE, "repo": F.MODELS[BASE]["repo"], "revision": revision,
           "adapter": ADAPTER_DIR, "weather": VARIANTS[model]["weather"], "weather_vars": list(WEATHER_VARS),
           "context_weeks": F.CONTEXT_WEEKS, "quantiles": list(F.QUANTILES), "zero_shot": False,
           "lora": LORA, "training": result.training, "prediction_length": prediction_length(model),
           "train_from": VARIANTS[model].get("train_from"), "validation": result.validation,
           "trained_on_series": result.series, "trained_until": str(result.cutoff.date()),
           "trainable_parameters": result.trainable_parameters, "total_parameters": result.total_parameters}
    (d / "foundation_config.json").write_text(json.dumps(cfg, indent=2), encoding="utf-8")
    return cfg


def load(directory: str | Path, device: str | None = None, batch_size: int = 8) -> tuple[dict, Predict]:
    """Pinned base checkpoint + the saved LoRA adapter (merged for inference)."""
    import torch
    from chronos import Chronos2Pipeline
    from peft import PeftModel

    d = Path(directory)
    cfg = json.loads((d / "foundation_config.json").read_text(encoding="utf-8"))
    device = device or ("cuda" if torch.cuda.is_available() else "cpu")
    base = Chronos2Pipeline.from_pretrained(cfg["repo"], revision=cfg.get("revision"), device_map=device,
                                            dtype=torch.float32)
    merged = PeftModel.from_pretrained(base.model, str(d / cfg["adapter"])).merge_and_unload()
    merged.eval()
    return cfg, make_predict(Chronos2Pipeline(model=merged), batch_size=batch_size)
