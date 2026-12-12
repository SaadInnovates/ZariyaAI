"""Observations -> the weekly series the models use (same rules as the Django analytics API).

Rules (ADR-0012, Sprint 3): invalid rows are never used, suspect rows are kept; isolated one-value spikes are
excluded (detected on the full daily history); a week (W-WED) = mean of its observed days; weeks without data stay
NaN — never filled. Weather: daily city values -> weekly mean temperature and total rainfall (NaN-aware).
"""

from __future__ import annotations

from dataclasses import dataclass
from datetime import date

import numpy as np
import pandas as pd

from pipelines.forecasting import config as C
from zariya_common.analytics import series as A


def weekly_from_observations(obs: pd.DataFrame) -> pd.DataFrame:
    """Daily observation rows (commodity, market, city, price_date, quality_status, *_price_std) -> long weekly
    frame [commodity, market, city, week_end, price, n_obs] on ONE common weekly calendar (empty weeks = NaN)."""
    obs = obs[obs["quality_status"] != "invalid"].copy()
    obs["price_date"] = pd.to_datetime(obs["price_date"])
    obs["price"] = A.representative_price(obs)
    parts = []
    for (commodity, market), rows in obs.groupby(["commodity", "market"], sort=True):
        s = A.to_series(rows, price_col="price")
        s = s[~A.isolated_spikes(s)]
        w = A.resample(s, "W")
        if w.empty:
            continue
        parts.append(pd.DataFrame({"commodity": commodity, "market": market, "city": rows["city"].iloc[0],
                                   "week_end": w.index, "price": w["value"].to_numpy(), "n_obs": w["n_obs"].to_numpy()}))
    if not parts:
        return pd.DataFrame(columns=["commodity", "market", "city", "week_end", "price", "n_obs"])
    weekly = pd.concat(parts, ignore_index=True)
    calendar = pd.date_range(weekly.week_end.min(), weekly.week_end.max(), freq=A.WEEK_RULE)
    full = []
    for (commodity, market, city), g in weekly.groupby(["commodity", "market", "city"], sort=True):
        g = g.set_index("week_end").reindex(calendar)
        full.append(pd.DataFrame({"commodity": commodity, "market": market, "city": city, "week_end": calendar,
                                  "price": g["price"].to_numpy(), "n_obs": g["n_obs"].fillna(0).astype(int).to_numpy()}))
    return pd.concat(full, ignore_index=True)


def to_wide(weekly: pd.DataFrame) -> pd.DataFrame:
    """Long weekly frame -> week_end x series_id matrix of prices (NaN = no observation that week)."""
    w = weekly.assign(series=[C.series_id(c, m) for c, m in zip(weekly.commodity, weekly.market)])
    wide = w.pivot(index="week_end", columns="series", values="price").sort_index()
    wide.index = pd.DatetimeIndex(wide.index, freq=A.WEEK_RULE)
    wide.columns.name = None
    return wide


def scope_series(available: list[str] | None = None, commodities=None) -> list[str]:
    """Series ids of the forecast scope: `commodities` (default: the core 7, ADR-0012 §8; ADR-0015 passes the
    catalog's forecast-enabled commodities) x the three city AMIS markets. With `available`, only those with data."""
    commodities = C.CORE_COMMODITIES if commodities is None else commodities
    ids = [C.series_id(c, f"{city}{C.MARKET_SUFFIX}") for c in commodities for city in C.CITIES]
    return [s for s in ids if available is None or s in set(available)]


@dataclass(frozen=True)
class GateStatus:
    series: str
    last_obs_date: date | None
    weeks_with_obs: int
    recent_share: float
    passes: bool
    reason: str
    status: str = "ok"                       # ok | unavailable | out_of_season (ADR-0015)
    seasonal: bool = False
    season: str = ""                         # in-season months of a seasonal series, e.g. "Nov–Apr"
    horizons: tuple[int, ...] = C.SERVED_HORIZONS   # served horizons whose target week is in season


def last_complete_week(as_of: date) -> pd.Timestamp:
    """End (Wednesday) of the last W-WED week that had ended on `as_of`: the forecast origin."""
    t = pd.Timestamp(as_of)
    return t - pd.Timedelta(days=(t.weekday() - 2) % 7)


def serving_gate(wide: pd.DataFrame, last_obs_dates: dict[str, date | None], as_of: date,
                 commodities=None, seasons: dict | None = None) -> list[GateStatus]:
    """ADR-0012 §8 serving gate with the ADR-0015 season rules, for every series in scope (also those without data:
    the reason says so). Seasonal series: coverage counts in-season weeks only; out of season -> `out_of_season`."""
    from pipelines.forecasting.season import SeasonProfile, season_profile

    origin = last_complete_week(as_of)
    out = []
    for sid in scope_series(commodities=commodities):
        col = wide[sid] if sid in wide else pd.Series(dtype="float64")
        weeks = int(col.notna().sum())
        last = last_obs_dates.get(sid)
        if last is None or weeks == 0:
            out.append(GateStatus(sid, None, 0, 0.0, False, "no AMIS data for this market", status="unavailable",
                                  horizons=()))
            continue
        prof = (seasons or {}).get(sid) or (season_profile(col, as_of) if len(col) else SeasonProfile())
        horizons = tuple(h for h in C.SERVED_HORIZONS if prof.contains(origin + pd.Timedelta(weeks=h)))
        season = prof.months()
        recent = col.loc[:pd.Timestamp(as_of)].tail(C.GATE_RECENT_WEEKS)
        if prof.seasonal:
            recent = recent[[prof.contains(t) for t in recent.index]]
        share = float(recent.notna().mean()) if len(recent) else 0.0
        if not horizons:
            out.append(GateStatus(sid, last, weeks, round(share, 4), False,
                                  f"out of season: AMIS usually publishes it {season}", status="out_of_season",
                                  seasonal=True, season=season, horizons=()))
            continue
        reasons = []
        if (as_of - last).days > C.GATE_MAX_AGE_DAYS:
            # in season, but the last price is from an earlier season (> 8 weeks ago): prices have not resumed yet
            resumed = not (prof.seasonal and (as_of - last).days > 56)
            reasons.append(f"no AMIS price since {last.isoformat()}" if resumed else
                           f"in season ({season}) but no AMIS price yet this season (last {last.isoformat()})")
        if weeks < C.GATE_MIN_WEEKS:
            reasons.append(f"only {weeks} weeks of history (< {C.GATE_MIN_WEEKS})")
        if share < C.GATE_MIN_RECENT_SHARE:
            scope_words = "in-season weeks" if prof.seasonal else "weeks"
            reasons.append(f"{share:.1%} of the {scope_words} in the last {C.GATE_RECENT_WEEKS} weeks observed "
                           f"(< {C.GATE_MIN_RECENT_SHARE:.0%})")
        out.append(GateStatus(sid, last, weeks, round(share, 4), not reasons, "; ".join(reasons) or "ok",
                              status="ok" if not reasons else "unavailable", seasonal=prof.seasonal, season=season,
                              horizons=horizons if not reasons else ()))
    return out


def weekly_weather(daily: pd.DataFrame) -> pd.DataFrame:
    """Daily weather [city, weather_date, temp_mean_c, precipitation_mm] -> week_end x (city, variable) frame:
    weekly mean temperature and total rainfall over the days that have a value (NaN if none)."""
    d = daily.copy()
    d["weather_date"] = pd.to_datetime(d["weather_date"])
    out = {}
    for city, g in d.groupby("city"):
        g = g.set_index("weather_date").sort_index()
        r = g.resample(A.WEEK_RULE)
        out[(city, "temp_mean_c")] = r["temp_mean_c"].mean()
        precip_n = r["precipitation_mm"].count()
        out[(city, "precip_mm")] = r["precipitation_mm"].sum(min_count=1).where(precip_n > 0)
    frame = pd.DataFrame(out).sort_index()
    frame.columns = pd.MultiIndex.from_tuples(frame.columns, names=["city", "variable"])
    return frame


def fit_climatology(wweather: pd.DataFrame, until: pd.Timestamp) -> pd.DataFrame:
    """Mean of each weekly weather column per ISO week-of-year, from weeks <= `until` only (no leakage)."""
    train = wweather.loc[:until]
    woy = train.index.isocalendar().week.to_numpy().clip(max=52)
    return train.groupby(woy).mean()


def weather_anomalies(wweather: pd.DataFrame, climatology: pd.DataFrame) -> pd.DataFrame:
    woy = wweather.index.isocalendar().week.to_numpy().clip(max=52)
    clim = climatology.reindex(woy)
    clim.index = wweather.index
    return wweather - clim.reindex(columns=wweather.columns)


def anchor(wide: pd.DataFrame) -> tuple[pd.DataFrame, pd.DataFrame]:
    """Forecast anchor per (week, series) = last observed value at or before that week, and its age in weeks.
    Uses only the past (forward fill); used inside model inputs only — stored data is never filled."""
    observed = wide.notna()
    value = wide.ffill()
    pos = pd.DataFrame(np.where(observed, np.arange(len(wide))[:, None], np.nan), index=wide.index, columns=wide.columns)
    age = (np.arange(len(wide))[:, None] - pos.ffill())
    return value, age


@dataclass(frozen=True)
class Snapshot:
    """A dataset snapshot written by `manage.py export_ml_dataset` (backend/django_core/apps/forecasts/snapshot.py)."""
    id: str
    manifest: dict
    weekly: pd.DataFrame            # long weekly panel (all AMIS markets of the in-scope commodities)
    wide: pd.DataFrame              # week_end x in-scope series id, complete weeks only (week_end <= as_of)
    weather_daily: pd.DataFrame
    wweather: pd.DataFrame          # weekly weather per city (weekly_weather)
    gate: pd.DataFrame              # serving-gate status as of the snapshot date
    scope: tuple[str, ...] = C.CORE_COMMODITIES   # forecast-enabled commodities (scope.json; core 7 before ADR-0015)


def read_snapshot(directory) -> Snapshot:
    import json
    from pathlib import Path

    d = Path(directory)
    manifest = json.loads((d / "manifest.json").read_text(encoding="utf-8"))
    weekly = pd.read_parquet(d / "weekly.parquet")
    weekly["week_end"] = pd.to_datetime(weekly["week_end"]).astype("datetime64[ns]")
    full = to_wide(weekly)
    scope_file = d / "scope.json"
    scope = (tuple(c["commodity"] for c in json.loads(scope_file.read_text(encoding="utf-8")))
             if scope_file.exists() else C.CORE_COMMODITIES)
    # only weeks that had ended on the snapshot date: a running week is a partial mean (same cut as serving)
    wide = full[scope_series(list(full.columns), commodities=scope)].loc[:pd.Timestamp(manifest["as_of"])]
    daily = pd.read_parquet(d / "weather_daily.parquet")
    wweather = weekly_weather(daily) if len(daily) else None
    gate = pd.DataFrame(json.loads((d / "series.json").read_text(encoding="utf-8")))
    return Snapshot(manifest["snapshot_id"], manifest, weekly, wide, daily, wweather, gate, scope)
