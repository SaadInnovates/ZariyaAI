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
