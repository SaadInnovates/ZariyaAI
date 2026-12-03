"""Per-series ARIMA on log prices with Fourier (yearly) terms as exogenous regressors (statsmodels SARIMAX).

- Missing weeks stay missing: the state-space (Kalman) filter skips them — nothing is filled.
- Parameters are estimated once per fold on weeks <= fold start (from TRAIN_FROM); for each test origin the
  fitted model is re-filtered on data <= origin with the SAME parameters (`apply(refit=False)`), then forecasts.
  So a forecast at origin t never sees a value after t.
- Point forecast = exp(mean of the log forecast) (the median in price space).
"""

from __future__ import annotations

import warnings

import numpy as np
import pandas as pd

from pipelines.forecasting import config as C
from pipelines.forecasting.splits import Fold

PERIOD = 52.18


def fourier(index: pd.DatetimeIndex, k: int) -> pd.DataFrame:
    woy = index.isocalendar().week.to_numpy().astype(float)
    cols = {}
    for i in range(1, k + 1):
        cols[f"sin{i}"] = np.sin(2 * np.pi * i * woy / PERIOD)
        cols[f"cos{i}"] = np.cos(2 * np.pi * i * woy / PERIOD)
    return pd.DataFrame(cols, index=index)


def walk_forward_arima(wide: pd.DataFrame, folds: list[Fold], horizons=C.EVALUATED_HORIZONS,
                       order=(1, 1, 1), fourier_k: int = 2, train_from: str = C.TRAIN_FROM,
                       min_train_weeks: int = 104) -> pd.DataFrame:
    """Predictions [series, origin, horizon, arima] for every test origin of every fold (series with too little
    training data are skipped and reported by their absence)."""
    from statsmodels.tsa.statespace.sarimax import SARIMAX

    max_h = max(horizons)
    full_index = pd.date_range(wide.index[0], wide.index[-1] + pd.Timedelta(weeks=max_h), freq=wide.index.freq or "W-WED")
    exog_all = fourier(full_index, fourier_k)
    rows = []
    for sid in wide.columns:
        y = np.log(wide[sid].loc[train_from:])
        for fold in folds:
            train = y.loc[:fold.start]
            if train.notna().sum() < min_train_weeks:
                continue
            with warnings.catch_warnings():
                warnings.simplefilter("ignore")
                try:
                    res = SARIMAX(train, exog=exog_all.loc[train.index], order=order, trend="n",
                                  enforce_stationarity=False, enforce_invertibility=False).fit(disp=False, maxiter=200)
                except (np.linalg.LinAlgError, ValueError):
                    continue
                for origin in fold.test_origins:
                    hist = y.loc[:origin]
                    if hist.iloc[-C.MAX_ANCHOR_AGE_WEEKS - 1:].notna().sum() == 0:
                        continue                                    # no recent value to anchor on
                    r = res.apply(hist, exog=exog_all.loc[hist.index], refit=False)
                    future = pd.date_range(origin + pd.Timedelta(weeks=1), periods=max_h, freq=full_index.freq)
                    fc = r.get_forecast(steps=max_h, exog=exog_all.loc[future]).predicted_mean.to_numpy()
                    for h in horizons:
                        rows.append({"series": sid, "origin": origin, "horizon": h, "arima": float(np.exp(fc[h - 1]))})
    return pd.DataFrame(rows, columns=["series", "origin", "horizon", "arima"])


def fit_params(wide: pd.DataFrame, until=None, order=(1, 1, 1), fourier_k: int = 2, train_from: str = C.TRAIN_FROM,
               min_train_weeks: int = 104) -> dict:
    """Production fit: estimated parameters per series on weeks <= `until` (default: the last week)."""
    from statsmodels.tsa.statespace.sarimax import SARIMAX

    until = pd.Timestamp(until) if until is not None else wide.index[-1]
    exog_all = fourier(wide.index, fourier_k)
    out = {"order": list(order), "fourier_k": fourier_k, "train_from": train_from, "params": {}}
    for sid in wide.columns:
        y = np.log(wide[sid].loc[train_from:until])
        if y.notna().sum() < min_train_weeks:
            continue
        with warnings.catch_warnings():
            warnings.simplefilter("ignore")
            try:
                res = SARIMAX(y, exog=exog_all.loc[y.index], order=order, trend="n", enforce_stationarity=False,
                              enforce_invertibility=False).fit(disp=False, maxiter=200)
            except (np.linalg.LinAlgError, ValueError):
                continue
        out["params"][sid] = [float(v) for v in res.params]
    return out


def forecast_series(y_wide_col: pd.Series, spec: dict, series: str, horizons) -> dict[int, float] | None:
    """Forecast one series from its stored parameters, filtering the history up to its last week (no refit)."""
    from statsmodels.tsa.statespace.sarimax import SARIMAX

    params = spec["params"].get(series)
    if params is None:
        return None
    k, max_h = spec["fourier_k"], max(horizons)
    y = np.log(y_wide_col.loc[spec["train_from"]:])
    full = pd.date_range(y.index[0], y.index[-1] + pd.Timedelta(weeks=max_h), freq="W-WED")
    exog = fourier(full, k)
    with warnings.catch_warnings():
        warnings.simplefilter("ignore")
        mod = SARIMAX(y, exog=exog.loc[y.index], order=tuple(spec["order"]), trend="n", enforce_stationarity=False,
                      enforce_invertibility=False)
        res = mod.filter(np.asarray(params))
        fc = res.get_forecast(steps=max_h, exog=exog.iloc[len(y):len(y) + max_h]).predicted_mean.to_numpy()
    return {h: float(np.exp(fc[h - 1])) for h in horizons}


def attach(frame: pd.DataFrame, preds: pd.DataFrame, column: str) -> pd.Series:
    """Map per-series predictions onto the rows of features.build_frame (NaN where there is none)."""
    key = pd.MultiIndex.from_frame(frame[["series", "origin", "horizon"]])
    p = preds.set_index(["series", "origin", "horizon"])[column]
    return pd.Series(p.reindex(key).to_numpy(), index=frame.index)
