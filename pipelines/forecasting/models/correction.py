"""Correction (stacking) model on top of Chronos-3 small (notebook 04h).

Chronos-3 cannot be fine-tuned (chronos-forecasting 3.0.0: `Chronos3Pipeline.fit` raises NotImplementedError; the
model card lists fine-tuning as "coming soon", checked 2026-12-13). Instead a small model is TRAINED ON OUR DATA to
correct its forecasts: one global XGBoost per horizon learns

    log(y_true / chronos_q50)

from what is known at the origin - the usual XGBoost features (`features.BASE_FEATURES`: lags, momentum, volatility,
season of the target week, commodity, city, group) plus what Chronos said (`c3_ratio` = log(q50 / anchor), its
forecast move, and `c3_spread` = log(q90 / q10), its uncertainty). Corrected forecast = q50 * exp(prediction); the
80 % range [q10, q90] is moved by the same factor.

Leakage (CLAUDE.md rule 7): the correction used for a fold is trained only on pairs whose TARGET week is on or before
that fold's refit date, so every training target was observed before the fold's first origin; the Chronos forecasts
in those pairs came from contexts up to their own origins (notebook 04b's walk-forward). Until a horizon has
MIN_TRAIN_PAIRS such pairs the fold keeps Chronos' forecast unchanged.
"""

from __future__ import annotations

import numpy as np
import pandas as pd

from pipelines.forecasting.features import BASE_FEATURES
from pipelines.forecasting.splits import Fold

NAME = "chronos3_small_corrected"
BASE_MODEL = "chronos3_small"
FEATURES = BASE_FEATURES + ["c3_ratio", "c3_spread"]
# deliberately small and strongly regularised: it should only learn systematic errors, not re-forecast the price
PARAMS = dict(n_estimators=300, max_depth=3, learning_rate=0.03, min_child_weight=20, subsample=0.8,
              colsample_bytree=0.8, reg_lambda=5.0, objective="reg:absoluteerror")
MIN_TRAIN_PAIRS = 2000


def correction_frame(frame: pd.DataFrame, base_quantiles: pd.DataFrame) -> pd.DataFrame:
    """`features.build_frame` rows + the base model's q10 / q50 / q90 (long table [series, origin, horizon, q10, q50,
    q90]) + the Chronos features and the correction target (NaN where the target week has no price)."""
    q = base_quantiles[["series", "origin", "horizon", "q10", "q50", "q90"]].copy()
    q["origin"] = pd.to_datetime(q["origin"])
    out = frame.merge(q, on=["series", "origin", "horizon"], how="left", validate="one_to_one")
    out.index = frame.index
    out["c3_ratio"] = np.log(out.q50 / out.anchor)
    out["c3_spread"] = np.log(out.q90.clip(lower=1e-6) / out.q10.clip(lower=1e-6))
    out["c_target"] = np.log(out.y_true / out.q50)
    return out


def walk_forward_correction(cf: pd.DataFrame, folds: list[Fold], params: dict | None = None,
                            min_train: int = MIN_TRAIN_PAIRS) -> tuple[pd.DataFrame, list[dict]]:
    """Corrected [q10, q50, q90] for every test origin of every fold (index = rows of `cf`), and one log line per
    (fold, horizon) fit. Refit at every fold on all earlier pairs whose target week <= the fold's refit date."""
    from pipelines.forecasting.models.xgb import XGBDirect

    out = pd.DataFrame(np.nan, index=cf.index, columns=["q10", "q50", "q90"])
    log: list[dict] = []
    usable = cf.q50.notna()
    for fold in folds:
        test = cf.origin.isin(fold.test_origins) & usable
        for h in sorted(cf.loc[test, "horizon"].unique()):
            rows = test & (cf.horizon == h)
            train = cf[(cf.horizon == h) & usable & cf.c_target.notna() & (cf.target_week <= fold.start)]
            if len(train) < min_train:
                factor = np.ones(int(rows.sum()))
                log.append({"fold": fold.number, "horizon": int(h), "train_pairs": len(train), "corrected": False})
            else:
                m = XGBDirect(int(h), **{**PARAMS, **(params or {})}).fit(train[FEATURES], train.c_target.to_numpy())
                factor = np.exp(m.predict(cf.loc[rows, FEATURES]))
                log.append({"fold": fold.number, "horizon": int(h), "train_pairs": len(train), "corrected": True,
                            "median_factor": float(np.median(factor))})
            for col in ("q10", "q50", "q90"):
                out.loc[rows, col] = cf.loc[rows, col].to_numpy() * factor
    return out, log


def fit_final(cf: pd.DataFrame, horizons, params: dict | None = None) -> dict:
    """Corrections trained on every pair with an observed target (for inspection: feature importance)."""
    from pipelines.forecasting.models.xgb import XGBDirect

    models = {}
    for h in horizons:
        train = cf[(cf.horizon == h) & cf.q50.notna() & cf.c_target.notna()]
        if len(train):
            models[int(h)] = XGBDirect(int(h), **{**PARAMS, **(params or {})}).fit(train[FEATURES], train.c_target.to_numpy())
    return models
