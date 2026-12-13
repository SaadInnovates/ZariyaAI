"""Glue shared by the ML notebooks 01-05 (+ 04b/04c zero-shot foundation models, 04d Chronos-2 LoRA): stored predictions, the candidate list, ranking and the final fit.

Every notebook stores its out-of-sample predictions as a long table [series, origin, horizon, <model>...] in
`artifacts/ml/<snapshot id>/<notebook>/predictions.parquet`. Notebook 05 maps them back onto the rows of one
`features.build_frame` and scores every model on the SAME pairs (metrics.summarise drops rows any model lacks).
"""

from __future__ import annotations

import json
import math
from pathlib import Path

import numpy as np
import pandas as pd

from pipelines.forecasting import config as C
from pipelines.forecasting import registry
from pipelines.forecasting.features import feature_columns

KEYS = ["series", "origin", "horizon"]
BASELINES = ("naive", "seasonal_naive", "ma4")
EARLY_TRAIN_FROM = "2008-01-02"                 # first W-WED week of the 2008-2018 Wednesday sample (ablation)

# XGBoost variants of notebook 03 (one global model per horizon, see models/xgb.py)
XGB_VARIANTS: dict[str, dict] = {
    "xgb": {"weather": False, "train_from": C.TRAIN_FROM},
    "xgb_weather": {"weather": True, "train_from": C.TRAIN_FROM},
    "xgb_from2008": {"weather": False, "train_from": EARLY_TRAIN_FROM},
}


def family_of(model: str) -> str:
    from pipelines.forecasting.models.finetune import VARIANTS as FINETUNED
    from pipelines.forecasting.models.foundation import MODELS as FOUNDATION

    if model in XGB_VARIANTS:
        return "xgboost"
    if model in FINETUNED:
        return "foundation_ft"
    if model in FOUNDATION:
        return "foundation"
    if model in ("arima", "gru", "lstm"):
        return model
    from pipelines.forecasting.models.chronos3_ft import ENSEMBLE

    if model == ENSEMBLE:
        return "ensemble"
    raise ValueError(f"unknown model {model!r}")


def results_dir(artifacts_dir: Path, snapshot_id: str, notebook: str) -> Path:
    d = Path(artifacts_dir) / "ml" / snapshot_id / notebook
    d.mkdir(parents=True, exist_ok=True)
    return d


def store_predictions(frame: pd.DataFrame, preds: dict[str, pd.Series], path: Path) -> pd.DataFrame:
    """Predictions aligned to `frame` rows -> long table (rows where every model is NaN are dropped)."""
    out = frame[KEYS].copy()
    for name, p in preds.items():
        out[name] = p.reindex(frame.index).to_numpy()
    out = out.dropna(subset=list(preds), how="all").reset_index(drop=True)
    out.to_parquet(path, index=False)
    return out


def _norm(df: pd.DataFrame) -> pd.DataFrame:
    df = df.copy()
    df["origin"] = pd.to_datetime(df["origin"]).astype("datetime64[ns]")
    df["horizon"] = df["horizon"].astype(int)
    return df


def align(frame: pd.DataFrame, stored: pd.DataFrame) -> dict[str, pd.Series]:
    """Long stored predictions -> one Series per model column, indexed like `frame` (NaN where none)."""
    key = pd.MultiIndex.from_frame(_norm(frame[KEYS]))
    s = _norm(stored).set_index(KEYS)
    if s.index.has_duplicates:
        raise ValueError("stored predictions have duplicate (series, origin, horizon) rows")
    return {c: pd.Series(s[c].reindex(key).to_numpy(), index=frame.index) for c in s.columns}


def gate_metrics(metrics: pd.DataFrame, model: str, horizons=C.SERVED_HORIZONS) -> dict[str, dict[str, float]]:
    """{"1": {"mase", "mae", "rmse", "smape", "n"}, ...} for the model, group 'all' (the promotion-gate input)."""
    m = metrics[(metrics.group == "all") & (metrics.model == model)].set_index("horizon")
    out = {}
    for h in horizons:
        if h in m.index:
            r = m.loc[h]
            out[str(h)] = {k: (None if pd.isna(r[k]) else float(r[k])) for k in ("mase", "mae", "rmse", "smape")}
            out[str(h)]["n"] = int(r["n"])
    return out


def rank_candidates(metrics: pd.DataFrame, candidates: list[str], production: dict | None = None,
                    horizons=C.GATE_HORIZONS) -> pd.DataFrame:
    """One row per candidate: mean MASE over the served horizons, promotion-gate result and reasons; best first.
    Candidates that pass the gate come first, then by mean MASE."""
    rows = []
    for name in candidates:
        gm = gate_metrics(metrics, name, horizons)
        mases = [v["mase"] for v in gm.values() if v["mase"] is not None]
        mean = float(np.mean(mases)) if len(mases) == len(horizons) else math.nan
        gate = registry.promotion_gate({h: v for h, v in gm.items()}, production, horizons)
        rows.append({"model": name, "family": family_of(name), "mean_mase": mean, "passes_gate": gate.passed,
                     "reasons": "; ".join(gate.reasons), **{f"mase_h{h}": gm.get(str(h), {}).get("mase") for h in horizons}})
    out = pd.DataFrame(rows)
    return out.sort_values(["passes_gate", "mean_mase"], ascending=[False, True], na_position="last").reset_index(drop=True)


def fit_final(model: str, wide: pd.DataFrame, wweather: pd.DataFrame | None, directory: Path,
              horizons=C.SERVED_HORIZONS, device: str | None = None, quick: bool = False) -> dict:
    """Fit the chosen model on every target known at the last week of `wide` and write its files into
    `directory` (the registry folder). Returns the metadata fields that depend on the model."""
    from pipelines.forecasting.features import build_frame

    family = family_of(model)
    directory = Path(directory)
    directory.mkdir(parents=True, exist_ok=True)
    if family == "xgboost":
        from pipelines.forecasting.models import xgb

        v = XGB_VARIANTS[model]
        feats = feature_columns(with_weather=v["weather"])
        frame = build_frame(wide, horizons=tuple(horizons), wweather=wweather if v["weather"] else None,
                            climatology_until=C.FIRST_ORIGIN)
        frame = frame[frame.target.notna() & (frame.origin >= pd.Timestamp(v["train_from"]))]
        models = {h: xgb.XGBDirect(h).fit(frame[frame.horizon == h][feats], frame[frame.horizon == h].target.to_numpy())
                  for h in horizons}
        xgb.save(models, directory)
        return {"features": feats, "train_from": v["train_from"], "climatology_until": C.FIRST_ORIGIN,
                "training_rows": {str(h): int((frame.horizon == h).sum()) for h in horizons}}
    if family == "foundation":                     # zero-shot: nothing is fitted, the checkpoint is pinned
        from pipelines.forecasting.models import foundation

        cfg = foundation.save_config(directory, model, foundation.resolve_revision(foundation.MODELS[model]["repo"]))
        return {"features": [], "train_from": None, "foundation": cfg}
    if family == "foundation_ft":                  # LoRA on everything up to the last complete week; adapter only
        from pipelines.forecasting.models import finetune, foundation

        revision = foundation.resolve_revision(foundation.MODELS[finetune.BASE]["repo"])
        result = finetune.finetune(model, wide, wide.index[-1], wweather, revision=revision, device=device, quick=quick,
                                   work_dir=directory / "_trainer")
        cfg = finetune.save(result, directory, model, revision)
        import shutil

        shutil.rmtree(directory / "_trainer", ignore_errors=True)       # trainer scratch, not part of the model
        return {"features": finetune.weather_features(model), "train_from": None, "foundation": cfg,
                "finetune_seconds": result.seconds}
    if family == "ensemble":                       # zero-shot Chronos-3 small + its LoRA copy, fitted up to the last week
        from pipelines.forecasting.models import chronos3_ft, foundation

        revision = foundation.resolve_revision(foundation.MODELS[chronos3_ft.BASE_MODEL]["repo"])
        result = chronos3_ft.finetune(wide, wide.index[-1], revision=revision, device=device, quick=quick,
                                      fixed_steps=chronos3_ft.QUICK_FINAL_STEPS if quick else chronos3_ft.FINAL_STEPS)
        cfg = chronos3_ft.save_ensemble(result, directory, revision)
        return {"features": [], "train_from": chronos3_ft.TRAIN_FROM, "foundation": cfg,
                "finetune_seconds": result.seconds}
    if family == "arima":
        from pipelines.forecasting.models.arima import fit_params

        spec = fit_params(wide)
        (directory / "arima_spec.json").write_text(json.dumps(spec, indent=2), encoding="utf-8")
        return {"features": [], "train_from": spec["train_from"], "series_with_parameters": sorted(spec["params"])}
    from pipelines.forecasting.models import rnn

    net, cfg = rnn.fit_final(wide, horizons=tuple(horizons), kind=family, device=device)
    rnn.save(net, cfg, directory)
    return {"features": [], "train_from": C.TRAIN_FROM, "train_info": cfg["train_info"]}
