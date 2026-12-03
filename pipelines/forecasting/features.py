"""Supervised rows for global models: one row per (series, origin week, horizon).

Leakage rules (ML_EXPERIMENTS §2, tested in test_forecasting_leakage.py):
- every feature at origin t is computed from weeks <= t only (shift/rolling on the past, forward fill = past only);
- the weather climatology is fitted on weeks before the FIRST test origin, so no fold sees later weather;
- the target y[t+h] is only in `y_true` / `target`, never in a feature.

Target transform: target = log(y[t+h] / anchor[t]) — the strong price trend (ADR-0012 context 3) then does not
have to be learned as a level. Prediction back-transform: yhat = anchor * exp(prediction).
"""

from __future__ import annotations

import numpy as np
import pandas as pd

from pipelines.forecasting import config as C
from pipelines.forecasting.data import anchor as anchor_of, fit_climatology, weather_anomalies

LAGS = (1, 2, 3, 4, 6, 8, 12, 26, 52)
MOMENTUM = (1, 4, 12, 26, 52)
WEATHER_WINDOWS = (4, 8, 12)
BASE_FEATURES = ([f"lag_{k}" for k in LAGS] + [f"mom_{k}" for k in MOMENTUM]
                 + ["vol_4", "vol_12", "anchor_age", "observed_now", "woy_sin", "woy_cos",
                    "commodity_id", "city_id", "perishable"])


def weather_feature_names() -> list[str]:
    return [f"wx_{v}_anom_{w}" for v in ("temp", "precip") for w in WEATHER_WINDOWS]


def build_frame(wide: pd.DataFrame, horizons=C.EVALUATED_HORIZONS, wweather: pd.DataFrame | None = None,
                climatology_until: str | pd.Timestamp = C.FIRST_ORIGIN) -> pd.DataFrame:
    """Rows for every in-wide series, origin with a usable anchor, and horizon. `y_true` is NaN where the target
    week has no observation (or lies in the future) — such rows can be predicted but never scored or trained on."""
    value, age = anchor_of(wide)
    logw = np.log(wide)
    loga = np.log(value)
    wx = None
    if wweather is not None:
        until = pd.Timestamp(climatology_until) - pd.Timedelta(weeks=1)
        anom = weather_anomalies(wweather, fit_climatology(wweather, until)).reindex(wide.index)
        wx = {}
        for city in anom.columns.get_level_values("city").unique():
            for var, name in (("temp_mean_c", "temp"), ("precip_mm", "precip")):
                s = anom[(city, var)]
                for w in WEATHER_WINDOWS:
                    wx[(city, f"wx_{name}_anom_{w}")] = s.rolling(w, min_periods=max(1, w // 2)).mean()

    commodity_ids = {c: i for i, c in enumerate(C.COMMODITIES)}
    city_ids = {c: i for i, c in enumerate(C.CITIES)}
    frames = []
    for sid in wide.columns:
        commodity, market = C.split_series_id(sid)
        city = market.removesuffix(C.MARKET_SUFFIX)
        a, la, lw = value[sid], loga[sid], logw[sid]
        ret = la.diff()
        base = {
            **{f"lag_{k}": lw.shift(k) - la for k in LAGS},
            **{f"mom_{k}": la - la.shift(k) for k in MOMENTUM},
            "vol_4": ret.rolling(4, min_periods=3).std(), "vol_12": ret.rolling(12, min_periods=8).std(),
            "anchor_age": age[sid], "observed_now": wide[sid].notna().astype(float),
        }
        feats = pd.DataFrame(base, index=wide.index)
        if wx is not None:
            for name in weather_feature_names():
                feats[name] = wx.get((city, name), pd.Series(np.nan, index=wide.index))
        for h in horizons:
            target_week = wide.index + pd.Timedelta(weeks=h)
            y_true = wide[sid].reindex(target_week).to_numpy()
            woy = target_week.isocalendar().week.to_numpy().astype(float)
            f = feats.copy()
            f["woy_sin"], f["woy_cos"] = np.sin(2 * np.pi * woy / 52.18), np.cos(2 * np.pi * woy / 52.18)
            f["series"], f["commodity"], f["market"], f["city"] = sid, commodity, market, city
            f["group"] = C.group_of(commodity)
            f["commodity_id"], f["city_id"] = commodity_ids.get(commodity, -1), city_ids.get(city, -1)
            f["perishable"] = float(commodity in C.PERISHABLES)
            f["origin"], f["horizon"], f["target_week"] = wide.index, h, target_week
            f["anchor"], f["y_true"] = a.to_numpy(), y_true
            f["target"] = np.log(y_true / a.to_numpy())
            frames.append(f.reset_index(drop=True))
    out = pd.concat(frames, ignore_index=True)
    out = out[out.anchor.notna() & (out.anchor_age <= C.MAX_ANCHOR_AGE_WEEKS)]
    return out.reset_index(drop=True)


def feature_columns(with_weather: bool) -> list[str]:
    return BASE_FEATURES + (weather_feature_names() if with_weather else [])
