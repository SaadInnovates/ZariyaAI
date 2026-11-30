"""Price-series analytics shared by notebooks and the Django analytics API (one implementation, same numbers).

Conventions
- A *series* is one commodity x market x price type, in its standard unit (PKR/kg for mass units).
- The *representative price* of an observation: AMIS publishes min / max / FQP ("fair quality price") and no
  average, PBS publishes an average -> `representative_price` takes FQP, else average, else the min-max midpoint.
- Gaps stay gaps: nothing here fills or interpolates missing days. Aggregations use only observed values and
  report how many observations went into each bucket.
- Percent values are percentages (12.5 = 12.5 %), rounded only at presentation time by callers.
"""

from __future__ import annotations

from dataclasses import dataclass

import numpy as np
import pandas as pd

# Weekly buckets end on Wednesday: AMIS history 2008-2018 is a Wednesday sample (ADR-0011), so a W-WED week
# contains exactly that sample, and from 2019 it aggregates the 7 daily values Thursday..Wednesday.
WEEK_RULE = "W-WED"
FREQ_RULES = {"D": "D", "W": WEEK_RULE, "M": "MS"}

# Isolated-spike rule (Sprint 3 review of the 1,650 robust-z "jumps"): a value that differs from BOTH neighbours by
# more than SPIKE_RATIO in the same direction, while the neighbours agree with each other within NEIGHBOUR_RATIO,
# and the neighbours are at most SPIKE_MAX_GAP_DAYS away. Examples in the data: onion Faisalabad 2022-12-30
# 175 -> 47.5 -> 182.5 PKR/kg; potato Faisalabad 2023-01-20 25 -> 75.5 -> 24.
SPIKE_RATIO = 1.5
NEIGHBOUR_RATIO = 1.25
SPIKE_MAX_GAP_DAYS = 7


def representative_price(df: pd.DataFrame) -> pd.Series:
    """FQP if present, else average, else (min + max) / 2 — all in the standard unit (`*_std` columns)."""
    out = pd.Series(np.nan, index=df.index, dtype="float64")
    for col in ("fqp_price_std", "avg_price_std"):
        if col in df:
            out = out.fillna(pd.to_numeric(df[col], errors="coerce"))
    if "min_price_std" in df and "max_price_std" in df:
        mid = (pd.to_numeric(df["min_price_std"], errors="coerce") + pd.to_numeric(df["max_price_std"], errors="coerce")) / 2
        out = out.fillna(mid)
    return out


def to_series(df: pd.DataFrame, date_col: str = "price_date", price_col: str | None = None) -> pd.Series:
    """Observation rows of ONE series -> float Series indexed by date (sorted, observed values only)."""
    prices = df[price_col] if price_col else representative_price(df)
    s = pd.Series(prices.to_numpy(dtype="float64"), index=pd.DatetimeIndex(pd.to_datetime(df[date_col])), name="price")
    s = s[s.notna()].sort_index()
    if s.index.has_duplicates:
        raise ValueError("series has duplicate dates — pass one commodity x market x price type")
    return s


def resample(s: pd.Series, freq: str = "W", how: str = "mean") -> pd.DataFrame:
    """Aggregate to D / W (W-WED) / M buckets. Empty buckets are kept with value NaN and n_obs 0."""
    if freq not in FREQ_RULES:
        raise ValueError(f"freq must be one of {sorted(FREQ_RULES)}")
    if s.empty:
        return pd.DataFrame(columns=["value", "n_obs"])
    r = s.resample(FREQ_RULES[freq])
    return pd.DataFrame({"value": getattr(r, how)(), "n_obs": r.count()})


def pct_change(s: pd.Series, periods: int = 1) -> pd.Series:
    """Percent change versus the value `periods` rows earlier (rows = observations or buckets; gaps not filled)."""
    return s.pct_change(periods=periods, fill_method=None) * 100


def moving_average(s: pd.Series, window_days: int, min_obs: int = 1) -> pd.Series:
    """Time-based trailing mean over `window_days` calendar days of observed values."""
    return s.rolling(f"{window_days}D", min_periods=min_obs).mean()


def change_over(s: pd.Series, days: int, tolerance_days: int = 3) -> dict:
    """Change from the observation nearest to (last date - days), looking back at most `tolerance_days` more,
    to the last observation. Returns None values when no reference observation exists."""
    if s.empty:
        return {"days": days, "from_date": None, "from_value": None, "to_date": None, "to_value": None,
                "abs_change": None, "pct_change": None}
    last_date, last_val = s.index[-1], float(s.iloc[-1])
    target = last_date - pd.Timedelta(days=days)
    window = s[(s.index <= target) & (s.index >= target - pd.Timedelta(days=tolerance_days))]
    if window.empty:
        return {"days": days, "from_date": None, "from_value": None, "to_date": last_date.date(),
                "to_value": last_val, "abs_change": None, "pct_change": None}
    ref_date, ref_val = window.index[-1], float(window.iloc[-1])
    return {"days": days, "from_date": ref_date.date(), "from_value": ref_val, "to_date": last_date.date(),
            "to_value": last_val, "abs_change": last_val - ref_val,
            "pct_change": (last_val / ref_val - 1) * 100 if ref_val else None}


def seasonal_profile(s: pd.Series, min_years: int = 3) -> pd.DataFrame:
    """Calendar-month profile: monthly means are divided by their calendar-year mean (index 100 = that year's
    average), then averaged across years. Only years with all 12 months observed are used, so a partial year
    cannot bias a month. Columns: month, index_mean, index_min, index_max, n_years."""
    m = s.resample("MS").mean().dropna()
    if m.empty:
        return pd.DataFrame(columns=["month", "index_mean", "index_min", "index_max", "n_years"])
    frame = pd.DataFrame({"value": m, "year": m.index.year, "month": m.index.month})
    full_years = frame.groupby("year").month.nunique()
    frame = frame[frame.year.isin(full_years[full_years == 12].index)]
    if frame.year.nunique() < min_years:
        return pd.DataFrame(columns=["month", "index_mean", "index_min", "index_max", "n_years"])
    frame["index"] = frame.value / frame.groupby("year").value.transform("mean") * 100
    prof = frame.groupby("month")["index"].agg(index_mean="mean", index_min="min", index_max="max", n_years="count")
    return prof.reset_index()


def year_over_year(s: pd.Series) -> pd.DataFrame:
    """Monthly mean and its % change versus the same month one year earlier (NaN if either month is missing)."""
    m = s.resample("MS").mean()
    prev = m.shift(12)
    return pd.DataFrame({"value": m, "value_prev_year": prev, "yoy_pct": (m / prev - 1) * 100}).dropna(subset=["value"])


def isolated_spikes(s: pd.Series, ratio: float = SPIKE_RATIO, neighbour_ratio: float = NEIGHBOUR_RATIO,
                    max_gap_days: int = SPIKE_MAX_GAP_DAYS) -> pd.Series:
    """Boolean Series: True where a value is an isolated one-observation spike (see module constants).
    Flags only — callers decide whether to exclude; values are never changed."""
    if len(s) < 3:
        return pd.Series(False, index=s.index)
    v = np.log(s.to_numpy(dtype="float64"))
    d = s.index.to_series()
    prev_v, next_v = np.roll(v, 1), np.roll(v, -1)
    gap_prev = (d - d.shift(1)).dt.days.to_numpy()
    gap_next = (d.shift(-1) - d).dt.days.to_numpy()
    up, down = v - prev_v, v - next_v
    lr, nr = np.log(ratio), np.log(neighbour_ratio)
    flag = ((np.abs(up) > lr) & (np.abs(down) > lr) & (np.sign(up) == np.sign(down))
            & (np.abs(next_v - prev_v) < nr) & (gap_prev <= max_gap_days) & (gap_next <= max_gap_days))
    flag[0] = flag[-1] = False
    return pd.Series(flag, index=s.index)


@dataclass(frozen=True)
class Coverage:
    first_date: object
    last_date: object
    n_obs: int
    calendar_days: int
    share_days_observed: float
    longest_gap_days: int
    n_obs_since_2019: int
    share_days_observed_since_2019: float
    weeks_with_obs: int
    weeks_total: int


def coverage(s: pd.Series, daily_from: str = "2019-01-01") -> Coverage:
    """How complete a series is, overall and in the daily-collection era (from `daily_from`)."""
    if s.empty:
        return Coverage(None, None, 0, 0, 0.0, 0, 0, 0.0, 0, 0)
    first, last = s.index[0], s.index[-1]
    days = (last - first).days + 1
    gaps = s.index.to_series().diff().dt.days.fillna(1)
    recent = s[s.index >= daily_from]
    recent_days = (last - max(first, pd.Timestamp(daily_from))).days + 1 if not recent.empty else 0
    weekly = s.resample(WEEK_RULE).count()
    return Coverage(first.date(), last.date(), int(len(s)), int(days), round(len(s) / days, 4),
                    int(gaps.max() - 1), int(len(recent)), round(len(recent) / recent_days, 4) if recent_days else 0.0,
                    int((weekly > 0).sum()), int(len(weekly)))


def naive_errors(s: pd.Series, horizons: list[int], seasonal_lag: int | None = None, since: str | None = None) -> pd.DataFrame:
    """Error of the naive forecast (value h steps ahead = last value; or the value `seasonal_lag` steps back when
    given) on a REGULAR series (one row per bucket, NaN for empty buckets). Steps are rows, so call it on a
    resampled series. Returns MAE, MAPE (%) and n per horizon — a difficulty yardstick, not a model."""
    rows = []
    for h in horizons:
        lag = seasonal_lag if seasonal_lag else h
        pred = s.shift(lag) if seasonal_lag else s.shift(h)
        err = pd.DataFrame({"y": s, "yhat": pred}).dropna()
        if since:
            err = err[err.index >= since]
        if err.empty:
            rows.append({"horizon": h, "mae": np.nan, "mape": np.nan, "n": 0}); continue
        ae = (err.y - err.yhat).abs()
        rows.append({"horizon": h, "mae": float(ae.mean()), "mape": float((ae / err.y.abs()).mean() * 100), "n": int(len(err))})
    return pd.DataFrame(rows)
