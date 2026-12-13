"""Experimental LoRA fine-tuning of Chronos-3 small (notebook 04i).

`Chronos3Pipeline.fit` is not available (chronos-forecasting 3.0.0 raises NotImplementedError; the model card says
"coming soon"). The model itself has a training path: `Chronos3Model.forward(context, future_target=...,
num_output_patches=...)` returns the quantile loss it was trained with (checked in the library source and with a
3-step test on 2026-12-13: the loss falls and the forecasts change). This module trains LoRA adapters (rank 8 on the
attention projections q / k / v / o, ~1.3 M of 157 M parameters) with that loss in our own loop. NOT an official
recipe - which is why it is evaluated against the production model before anything else.

Data: every in-scope series from 2015, one training example per (series, week t) with an observed price at t:
context = the series' weekly prices up to t (at most CONTEXT_WEEKS, missing weeks stay NaN - never filled), target =
the next PREDICTION_LENGTH weeks (NaN where unobserved; masked in the loss).

Leakage (rule 7): for an adapter with cutoff c, training targets end on or before c - VALIDATION_WEEKS; validation
targets lie in (c - VALIDATION_WEEKS, c]; the adapter only scores folds that start on or after c
(`finetune.folds_of`). The best validation step's adapter is kept.
"""

from __future__ import annotations

import copy
import time
from dataclasses import dataclass
from typing import Any

import numpy as np
import pandas as pd

from pipelines.forecasting.models import foundation as F

NAME = "chronos3_small_lora"
BASE_MODEL = "chronos3_small"
# Served model (owner decision 2026-12-13): a weighted average of zero-shot Chronos-3 small and the LoRA-tuned copy.
# The weight was chosen on the 2023-2024 walk-forward folds only (grid 0..1 by 0.1, best mean MASE at 1 / 2 / 4
# weeks) and then checked on 2025-2026: 0.9279 / 0.8923 / 0.8254 vs zero-shot 0.9292 / 0.8950 / 0.8287.
ENSEMBLE = "chronos3_small_ens"
ENSEMBLE_WEIGHT = 0.3                  # share of the fine-tuned model; 1 - this = zero-shot Chronos-3 small
ADAPTER_FILE = "lora_adapter.pt"
TRAIN_FROM = "2015-01-01"
PREDICTION_LENGTH = 8          # up to 4 weeks ahead + an anchor up to 4 weeks old
VALIDATION_WEEKS = 8
LORA = {"r": 8, "lora_alpha": 16, "lora_dropout": 0.0, "target_modules": ["q", "k", "v", "o"]}
TRAINING = {"learning_rate": 5e-5, "num_steps": 600, "batch_size": 64, "eval_every": 100, "grad_clip": 1.0,
            "weight_decay": 0.0, "seed": 42}
QUICK_TRAINING = {**TRAINING, "num_steps": 6, "batch_size": 8, "eval_every": 3}
# Final (served) fit: a fixed number of steps instead of picking the best step on the last 8 weeks. The yearly
# backtest adapters (04i) kept steps 100 / 200 / 100 / 0; picking on only 8 weeks chose step 0 in the 2026-12-13 run,
# which left the "ensemble" identical to zero-shot. 100 = the most common backtest choice.
FINAL_STEPS = 100
QUICK_FINAL_STEPS = 3


@dataclass
class Windows:
    contexts: list[np.ndarray]
    targets: np.ndarray            # (n, PREDICTION_LENGTH)
    series: list[str]
    origins: list[pd.Timestamp]


def make_windows(wide: pd.DataFrame, first_origin: pd.Timestamp | None, last_origin: pd.Timestamp,
                 target_until: pd.Timestamp, train_from: str = TRAIN_FROM, context_weeks: int = F.CONTEXT_WEEKS,
                 horizon: int = PREDICTION_LENGTH) -> Windows:
    """Examples for origins in [first_origin, last_origin] with an observed price at the origin; targets after
    `target_until` are hidden (NaN), so nothing later than `target_until` is ever used as a label."""
    w = wide.loc[pd.Timestamp(train_from):]
    contexts, targets, series, origins = [], [], [], []
    idx = w.index
    for sid in w.columns:
        v = w[sid].to_numpy(dtype="float64")
        for i, t in enumerate(idx):
            if t > last_origin or (first_origin is not None and t < first_origin) or np.isnan(v[i]):
                continue
            fut = v[i + 1:i + 1 + horizon]
            fut_dates = idx[i + 1:i + 1 + horizon]
            fut = np.where(fut_dates <= target_until, fut, np.nan)
            if len(fut) < horizon:
                fut = np.concatenate([fut, np.full(horizon - len(fut), np.nan)])
            if np.isnan(fut).all():
                continue
            ctx = v[max(0, i + 1 - context_weeks):i + 1]
            first = np.flatnonzero(~np.isnan(ctx))[0]
            contexts.append(ctx[first:].astype("float32"))
            targets.append(fut.astype("float32"))
            series.append(sid)
            origins.append(t)
    return Windows(contexts, np.asarray(targets, dtype="float32").reshape(-1, horizon), series, origins)


def split_for_cutoff(wide: pd.DataFrame, cutoff: pd.Timestamp, train_from: str = TRAIN_FROM) -> tuple[Windows, Windows]:
    """Training examples (targets <= cutoff - VALIDATION_WEEKS) and validation examples whose targets lie only in
    the held-out last VALIDATION_WEEKS weeks before the cutoff (origins from the start of that block)."""
    val_start = cutoff - pd.Timedelta(weeks=VALIDATION_WEEKS)
    train = make_windows(wide, None, val_start - pd.Timedelta(weeks=1), val_start, train_from)
    val = make_windows(wide, val_start, cutoff - pd.Timedelta(weeks=1), cutoff, train_from)
    return train, val


def _batch(contexts: list[np.ndarray]):
    import torch

    n = max(len(c) for c in contexts)
    out = np.full((len(contexts), n), np.nan, dtype="float32")
    for i, c in enumerate(contexts):
        out[i, n - len(c):] = c                    # left-pad with NaN (= missing)
    return torch.from_numpy(out)


def _loss(model, win: Windows, rows: np.ndarray, device) -> Any:
    import torch

    ctx = _batch([win.contexts[i] for i in rows]).to(device)
    fut = torch.from_numpy(win.targets[rows]).to(device)
    return model(context=ctx, future_target=fut, num_output_patches=1).loss


@dataclass
class TuneResult:
    pipeline: Any
    cutoff: pd.Timestamp
    train_examples: int
    validation_examples: int
    log: list[dict]
    best_step: int
    seconds: float
    trainable_parameters: int
    adapter_state: dict | None = None      # the kept LoRA weights (None when step 0 = the untouched model won)
    steps_rule: str = "best validation step"


def finetune(wide: pd.DataFrame, cutoff: pd.Timestamp, revision: str | None = None, device: str | None = None,
             quick: bool = False, fixed_steps: int | None = None) -> TuneResult:
    """LoRA on Chronos-3 small. Default: train `num_steps` and keep the step with the lowest validation loss (step 0
    = the untouched model). `fixed_steps`: train exactly that many steps and keep them (validation only logged)."""
    import torch
    from chronos import Chronos3Pipeline
    from peft import LoraConfig, get_peft_model

    cfg = dict(QUICK_TRAINING if quick else TRAINING)
    if fixed_steps is not None:
        if fixed_steps < 1:
            raise ValueError("fixed_steps must be >= 1")
        cfg.update(num_steps=fixed_steps, eval_every=fixed_steps)
    device = device or ("cuda" if torch.cuda.is_available() else "cpu")
    torch.manual_seed(cfg["seed"])
    rng = np.random.default_rng(cfg["seed"])
    t0 = time.time()
    train, val = split_for_cutoff(wide, cutoff)
    if not train.contexts or not val.contexts:
        raise ValueError(f"no training or validation examples before {cutoff.date()}")
    pipe = Chronos3Pipeline.from_pretrained(F.MODELS[BASE_MODEL]["repo"], revision=revision, dtype=torch.float32,
                                            device_map=device)
    model = get_peft_model(pipe.model, LoraConfig(**LORA))
    params = [p for p in model.parameters() if p.requires_grad]
    opt = torch.optim.AdamW(params, lr=cfg["learning_rate"], weight_decay=cfg["weight_decay"])

    def validate() -> float:
        model.eval()
        total, n = 0.0, 0
        with torch.no_grad():
            for s in range(0, len(val.contexts), cfg["batch_size"]):
                rows = np.arange(s, min(s + cfg["batch_size"], len(val.contexts)))
                total += float(_loss(model, val, rows, device)) * len(rows)
                n += len(rows)
        model.train()
        return total / n

    log = [{"step": 0, "eval_loss": validate()}]               # the untouched model: the bar to beat
    best = {"step": 0, "loss": log[0]["eval_loss"],
            "state": {k: v.detach().clone() for k, v in model.state_dict().items() if "lora_" in k}}
    model.train()
    for step in range(1, cfg["num_steps"] + 1):
        rows = rng.integers(0, len(train.contexts), cfg["batch_size"])
        loss = _loss(model, train, rows, device)
        opt.zero_grad(set_to_none=True)
        loss.backward()
        torch.nn.utils.clip_grad_norm_(params, cfg["grad_clip"])
        opt.step()
        if step % max(1, cfg["num_steps"] // 20) == 0:
            log.append({"step": step, "loss": float(loss.detach())})
        if step % cfg["eval_every"] == 0 or step == cfg["num_steps"]:
            ev = validate()
            log.append({"step": step, "eval_loss": ev})
            if ev < best["loss"] or (fixed_steps is not None and step == cfg["num_steps"]):
                best = {"step": step, "loss": ev,
                        "state": {k: v.detach().clone() for k, v in model.state_dict().items() if "lora_" in k}}
    model.load_state_dict(best["state"], strict=False)          # best validation step (0 = no change at all)
    merged = copy.deepcopy(model).merge_and_unload()
    merged.eval()
    state = {k: v.cpu() for k, v in best["state"].items()} if best["step"] > 0 else None
    return TuneResult(Chronos3Pipeline(model=merged), pd.Timestamp(cutoff), len(train.contexts), len(val.contexts),
                      log, int(best["step"]), round(time.time() - t0, 1), int(sum(p.numel() for p in params)), state,
                      f"fixed {fixed_steps} steps" if fixed_steps is not None else "best validation step")


def make_predictor(pipe, batch_size: int = 256) -> F.Predictor:
    """Same call as the zero-shot Chronos predictor: every series on its own (cross_learning=False)."""
    import torch

    def predict(contexts: list[np.ndarray], steps: int) -> np.ndarray:
        q, _ = pipe.predict_quantiles([torch.tensor(c, dtype=torch.float32) for c in contexts],
                                      prediction_length=steps, quantile_levels=list(F.QUANTILES),
                                      batch_size=batch_size, cross_learning=False)
        return np.stack([np.asarray(t.float().cpu()).reshape(steps, len(F.QUANTILES)) for t in q])

    return predict


# ------------------------------------------------------------------------------------------- served ensemble

def save_ensemble(result: TuneResult, directory, revision: str | None, weight: float = ENSEMBLE_WEIGHT) -> dict:
    """foundation_config.json (+ the LoRA weights when training helped). With no adapter (best step 0) the ensemble
    is plain zero-shot Chronos-3 small, and the config says so."""
    import json
    from pathlib import Path

    import torch

    d = Path(directory)
    d.mkdir(parents=True, exist_ok=True)
    adapter = None
    if result.adapter_state is not None:
        torch.save(result.adapter_state, d / ADAPTER_FILE)
        adapter = ADAPTER_FILE
    cfg = {"model": ENSEMBLE, "library": "chronos", "base": BASE_MODEL, "repo": F.MODELS[BASE_MODEL]["repo"],
           "revision": revision, "adapter": adapter, "weight_finetuned": weight if adapter else 0.0,
           "weight_chosen_on": "walk-forward folds 2023-2024 (grid 0..1 by 0.1)", "lora": LORA, "training": TRAINING,
           "prediction_length": PREDICTION_LENGTH, "train_from": TRAIN_FROM, "trained_until": str(result.cutoff.date()),
           "best_step": result.best_step, "steps_rule": result.steps_rule, "train_examples": result.train_examples,
           "validation_examples": result.validation_examples, "trainable_parameters": result.trainable_parameters,
           "context_weeks": F.CONTEXT_WEEKS, "quantiles": list(F.QUANTILES), "zero_shot": adapter is None}
    (d / "foundation_config.json").write_text(json.dumps(cfg, indent=2), encoding="utf-8")
    return cfg


def blend(zero_shot: F.Predictor, tuned: F.Predictor | None, weight: float) -> F.Predictor:
    """Weighted average of the two models' quantiles (each quantile averaged separately)."""
    if tuned is None or weight <= 0:
        return zero_shot

    def predict(contexts: list[np.ndarray], steps: int) -> np.ndarray:
        return (1 - weight) * zero_shot(contexts, steps) + weight * tuned(contexts, steps)

    return predict


def load_ensemble(directory, device: str | None = None, batch_size: int = 8) -> tuple[dict, F.Predictor]:
    """Pinned Chronos-3 small (zero-shot) + a copy with the saved LoRA weights merged in, blended by the saved weight."""
    import json
    from pathlib import Path

    import torch
    from chronos import Chronos3Pipeline

    d = Path(directory)
    cfg = json.loads((d / "foundation_config.json").read_text(encoding="utf-8"))
    device = device or ("cuda" if torch.cuda.is_available() else "cpu")
    base = Chronos3Pipeline.from_pretrained(cfg["repo"], revision=cfg.get("revision"), dtype=torch.float32,
                                            device_map=device)
    tuned = None
    if cfg.get("adapter"):
        from peft import LoraConfig, get_peft_model

        model = get_peft_model(copy.deepcopy(base.model), LoraConfig(**cfg["lora"]))
        state = torch.load(d / cfg["adapter"], map_location=device)
        missing = [k for k in state if k not in model.state_dict()]
        if missing:
            raise RuntimeError(f"adapter does not match the model: {missing[:3]}")
        model.load_state_dict(state, strict=False)
        merged = model.merge_and_unload()
        merged.eval()
        tuned = make_predictor(Chronos3Pipeline(model=merged), batch_size=batch_size)
    return cfg, blend(make_predictor(base, batch_size=batch_size), tuned, float(cfg.get("weight_finetuned", 0.0)))
