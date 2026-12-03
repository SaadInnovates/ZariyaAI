"""Global XGBoost direct model: one model per horizon over all series, predicting log(y[t+h] / anchor[t]).
Missing feature values (gaps, short history) are handled natively by XGBoost — never filled."""

from __future__ import annotations

import numpy as np
import pandas as pd

DEFAULT_PARAMS = dict(n_estimators=400, max_depth=4, learning_rate=0.05, subsample=0.8, colsample_bytree=0.8,
                      min_child_weight=5, reg_lambda=1.0, objective="reg:absoluteerror", tree_method="hist",
                      random_state=42, n_jobs=-1)


class XGBDirect:
    def __init__(self, horizon: int, **params):
        from xgboost import XGBRegressor

        self.horizon = horizon
        self.params = {**DEFAULT_PARAMS, **params}
        self.model = XGBRegressor(**self.params)

    def fit(self, X: pd.DataFrame, y: np.ndarray) -> "XGBDirect":
        self.model.fit(X.to_numpy(dtype="float32"), y)
        self.features_ = list(X.columns)
        return self

    def predict(self, X: pd.DataFrame) -> np.ndarray:
        return self.model.predict(X[self.features_].to_numpy(dtype="float32"))

    def importance(self) -> pd.Series:
        return pd.Series(self.model.feature_importances_, index=self.features_).sort_values(ascending=False)


def save(models: dict[int, XGBDirect], directory) -> None:
    """One `xgb_h{h}.json` per horizon (XGBoost's own portable format, no pickle)."""
    from pathlib import Path

    d = Path(directory)
    d.mkdir(parents=True, exist_ok=True)
    for h, m in models.items():
        m.model.save_model(d / f"xgb_h{h}.json")


def load(directory, horizons, features: list[str]) -> dict[int, XGBDirect]:
    from pathlib import Path

    out = {}
    for h in horizons:
        m = XGBDirect(h)
        m.model.load_model(Path(directory) / f"xgb_h{h}.json")
        m.features_ = list(features)
        out[h] = m
    return out
