"""Walk-forward evaluation for global row models + one tidy metrics table.

A *row model* has `fit(X, y)` and `predict(X) -> log-ratio predictions` (the `target` of features.build_frame).
For every fold and horizon it is refitted on rows whose target was known at the fold start (splits.train_mask) and
predicts that fold's test origins. Models that work per series (ARIMA, RNN) produce the same `pairs` layout.
"""

from __future__ import annotations

from typing import Callable, Protocol

import numpy as np
import pandas as pd

from pipelines.forecasting import config as C
from pipelines.forecasting.metrics import summarise
from pipelines.forecasting.splits import Fold, train_mask


class RowModel(Protocol):
    def fit(self, X: pd.DataFrame, y: np.ndarray) -> "RowModel": ...
    def predict(self, X: pd.DataFrame) -> np.ndarray: ...


def walk_forward_predict(frame: pd.DataFrame, folds: list[Fold], make_model: Callable[[int], RowModel],
                         features: list[str], horizons=C.EVALUATED_HORIZONS, train_from: str = C.TRAIN_FROM) -> pd.Series:
    """Out-of-sample price predictions (PKR/kg) for every test row of every fold; NaN elsewhere.
    `train_from` sets the earliest training origin (the 2008-2018 ablation of ADR-0012 §4 passes an earlier date)."""
    pred = pd.Series(np.nan, index=frame.index, dtype="float64")
    for fold in folds:
        test_origins = set(fold.test_origins)
        for h in horizons:
            at_h = frame.horizon == h
            train = frame[at_h & train_mask(frame.origin, h, fold, train_from) & frame.target.notna()]
            test = frame[at_h & frame.origin.isin(test_origins)]
            if train.empty or test.empty:
                continue
            model = make_model(h).fit(train[features], train.target.to_numpy())
            pred.loc[test.index] = test.anchor.to_numpy() * np.exp(model.predict(test[features]))
    return pred


def pairs_table(frame: pd.DataFrame, folds: list[Fold], predictions: dict[str, pd.Series]) -> pd.DataFrame:
    """Scorable rows (test origins of the folds, observed target) with y_true, the baselines and each model."""
    test_origins = {o for f in folds for o in f.test_origins}
    keep = frame.origin.isin(test_origins) & frame.y_true.notna()
    cols = ["series", "commodity", "city", "group", "origin", "horizon", "target_week", "anchor", "y_true"]
    out = frame.loc[keep, cols].copy()
    for name, p in predictions.items():
        out[name] = p.reindex(out.index).to_numpy()
    return out


def metrics_table(pairs: pd.DataFrame, models: list[str]) -> pd.DataFrame:
    """MAE / RMSE / sMAPE / naive-scaled MASE per horizon, overall and per group (perishable / staple)."""
    overall = summarise(pairs, models, by=("horizon",)).assign(group="all")
    by_group = summarise(pairs, models, by=("group", "horizon"))
    return pd.concat([overall, by_group], ignore_index=True)[["group", "horizon", "model", "n", "mae", "rmse", "smape", "mase"]]


def series_metrics(pairs: pd.DataFrame, model: str, horizons=C.SERVED_HORIZONS) -> dict:
    """ADR-0015 per-series accuracy of one model: {series: {"h": {"mase", "n"}}} at the served horizons, over every
    walk-forward pair where the model and the naive forecast exist. Saved as `series_metrics.json` next to the model;
    the ML service serves a horizon of a series only if mase < 1 with n >= SERIES_MIN_PAIRS."""
    s = summarise(pairs[pairs.horizon.isin(horizons)], [model], by=("series", "horizon"))
    s = s[s.model == model]
    out: dict = {}
    for r in s.itertuples():
        m = float(r.mase)
        out.setdefault(r.series, {})[str(int(r.horizon))] = {"mase": round(m, 4) if np.isfinite(m) else None,
                                                             "n": int(r.n)}
    return out


def series_served_count(sm: dict, min_pairs: int = C.SERIES_MIN_PAIRS) -> dict[str, int]:
    """How many series pass the per-series check at each horizon (for the run summary)."""
    hs = sorted({h for v in sm.values() for h in v}, key=int)
    return {h: sum(1 for v in sm.values() if v.get(h) and v[h]["mase"] is not None and v[h]["mase"] < 1
                   and v[h]["n"] >= min_pairs) for h in hs}
