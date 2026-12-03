"""Forecast metrics (ML_EXPERIMENTS §3). MASE here = MAE of the model / MAE of the naive forecast on the SAME
(series, origin, horizon) pairs — the naive-scaled gate metric of ADR-0012 §6 (< 1 = better than naive)."""

from __future__ import annotations

import numpy as np
import pandas as pd


def mae(y, yhat) -> float:
    return float(np.mean(np.abs(np.asarray(y, float) - np.asarray(yhat, float))))


def rmse(y, yhat) -> float:
    return float(np.sqrt(np.mean((np.asarray(y, float) - np.asarray(yhat, float)) ** 2)))


def smape(y, yhat) -> float:
    """Symmetric MAPE in percent (0-200). Prices are positive, so the denominator is never zero here."""
    y, yhat = np.asarray(y, float), np.asarray(yhat, float)
    return float(np.mean(2 * np.abs(yhat - y) / (np.abs(y) + np.abs(yhat))) * 100)


def mase(y, yhat, naive) -> float:
    denom = mae(y, naive)
    return float("nan") if denom == 0 else mae(y, yhat) / denom


def summarise(pairs: pd.DataFrame, models: list[str], by: tuple[str, ...] = ("horizon",)) -> pd.DataFrame:
    """`pairs` has y_true, naive and one prediction column per model. Every model is scored on the rows where ALL
    listed models and the naive forecast exist (identical pairs), so the numbers are comparable."""
    cols = list(dict.fromkeys(["naive", *models]))
    ok = pairs.dropna(subset=["y_true", *cols])
    rows = []
    for key, g in ok.groupby(list(by)) if by else [((), ok)]:
        key = key if isinstance(key, tuple) else (key,)
        for m in cols:
            rows.append({**dict(zip(by, key)), "model": m, "n": len(g), "mae": mae(g.y_true, g[m]),
                         "rmse": rmse(g.y_true, g[m]), "smape": smape(g.y_true, g[m]), "mase": mase(g.y_true, g[m], g.naive)})
    return pd.DataFrame(rows)
