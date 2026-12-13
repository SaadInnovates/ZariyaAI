"""Analytics service layer: database rows -> `zariya_common.analytics.series` functions -> plain dicts.

The REST API, and later the AI assistant's tools, call these functions; notebooks call the same shared
`series` functions on the same rows, so the numbers agree (tested in tests/test_analytics_api.py).

Rules applied here:
- invalid observations are never used; suspect ones are used and marked;
- isolated spikes (likely data-entry errors, see `series.isolated_spikes`) are left out of every computed
  statistic and marked in the daily history — values are never altered;
- gaps are not filled; every aggregate reports how many observations it is based on;
- wholesale and retail are separate series (price_type is part of the key), and one series has one source.
"""

from __future__ import annotations

import math
from dataclasses import dataclass
from datetime import date

import pandas as pd

from apps.catalog.models import Market
from apps.prices.models import PriceObservation, QualityStatus
from apps.sources.freshness import compute_freshness
from apps.sources.freshness_service import consecutive_failed_runs
from apps.sources.models import DataSource
from zariya_common.analytics import insights as I
from zariya_common.analytics import series as A
from zariya_common.utilities.timeutils import today_pkt

ROW_FIELDS = ["price_date", "min_price_std", "max_price_std", "avg_price_std", "fqp_price_std", "quality_status",
              "unit_std__code", "source__code", "raw_fetch__sha256", "fetched_at"]
PRICE_COLS = ["min_price_std", "max_price_std", "avg_price_std", "fqp_price_std"]


class AnalyticsError(ValueError):
    """A request that cannot be answered as asked (unknown series, ambiguous source, ...). Maps to HTTP 400/404."""

    def __init__(self, message: str, status: int = 400):
        super().__init__(message)
        self.status = status


@dataclass(frozen=True)
class SeriesKey:
    commodity: str
    market: str
    price_type: str = "wholesale"
    source: str | None = None

    def label(self) -> dict:
        return {"commodity": self.commodity, "market": self.market, "price_type": self.price_type}


@dataclass
class SeriesData:
    key: SeriesKey
    source: str
    unit: str
    rows: pd.DataFrame          # all usable rows (valid + suspect), sorted by date, with `price` and `isolated_spike`
    series: pd.Series           # analysis series: representative price, isolated spikes left out

    @property
    def empty(self) -> bool:
        return self.rows.empty


def _num(x, digits: int = 2):
    if x is None:
        return None
    try:
        f = float(x)
    except (TypeError, ValueError):
        return None
    return None if math.isnan(f) else round(f, digits)


def load_series(key: SeriesKey, date_from: date | None = None, date_to: date | None = None) -> SeriesData:
    """Load one series. Spike detection runs on the FULL history (so a date filter cannot change which values
    count as spikes); the date filter is applied afterwards."""
    qs = (PriceObservation.objects.filter(commodity__code=key.commodity, market__code=key.market,
                                          price_type=key.price_type)
          .exclude(quality_status=QualityStatus.INVALID))
    if key.source:
        qs = qs.filter(source__code=key.source)
    sources = sorted(set(qs.order_by().values_list("source__code", flat=True).distinct()))
    if not sources:
        raise AnalyticsError(f"no data for {key.commodity} @ {key.market} ({key.price_type})"
                             + (f" from {key.source}" if key.source else ""), status=404)
    if len(sources) > 1:
        raise AnalyticsError(f"several sources publish this series ({', '.join(sources)}); pass source=", status=400)
    units = sorted(set(qs.order_by().values_list("unit_std__code", flat=True).distinct()))
    if len(units) > 1:
        raise AnalyticsError(f"series has several units ({', '.join(units)}); they are never mixed", status=400)

    df = pd.DataFrame.from_records(qs.order_by("price_date").values(*ROW_FIELDS), columns=ROW_FIELDS)
    for c in PRICE_COLS:
        df[c] = pd.to_numeric(df[c], errors="coerce").astype("float64")
    df["price_date"] = pd.to_datetime(df["price_date"])
    df["price"] = A.representative_price(df)
    full = A.to_series(df, price_col="price")
    spikes = A.isolated_spikes(full)
    df["isolated_spike"] = df["price_date"].map(spikes).fillna(False).astype(bool)

    if date_from:
        df = df[df.price_date >= pd.Timestamp(date_from)]
    if date_to:
        df = df[df.price_date <= pd.Timestamp(date_to)]
    df = df.reset_index(drop=True)
    analysis = A.to_series(df[~df.isolated_spike], price_col="price") if len(df) else pd.Series(dtype="float64")
    return SeriesData(key, sources[0], units[0], df, analysis)


def _freshness(source_code: str, latest: date | None, today: date | None = None) -> dict:
    src = DataSource.objects.get(code=source_code)
    f = compute_freshness(latest_observation_date=latest, today=today or today_pkt(),
                          delayed_after_days=src.delayed_after_days, stale_after_days=src.stale_after_days,
                          consecutive_failures=consecutive_failed_runs(src),
                          unavailable_after_failures=src.unavailable_after_failures)
    return {"status": f.status, "age_days": f.age_days, "latest_observation_date": latest, "source": source_code}


def _row_out(r: pd.Series) -> dict:
    return {"date": r.price_date.date(), "price": _num(r.price), "min": _num(r.min_price_std), "max": _num(r.max_price_std),
            "quality_status": r.quality_status, "isolated_spike": bool(r.isolated_spike)}


# ---------------------------------------------------------------- latest / history

def latest(key: SeriesKey, today: date | None = None) -> dict:
    data = load_series(key)
    r = data.rows.iloc[-1]
    return {**key.label(), "source": data.source, "unit": data.unit, "observation": _row_out(r),
            "raw_sha256": r.raw_fetch__sha256, "fetched_at": r.fetched_at,
            "freshness": _freshness(data.source, r.price_date.date(), today)}


def history(key: SeriesKey, freq: str = "D", date_from: date | None = None, date_to: date | None = None) -> dict:
    data = load_series(key, date_from, date_to)
    base = {**key.label(), "source": data.source, "unit": data.unit, "freq": freq}
    if freq == "D":
        return {**base, "points": [_row_out(r) for _, r in data.rows.iterrows()],
                "note": "observed days only; missing days are absent, not filled"}
    agg = A.resample(data.series, freq)
    return {**base, "points": [{"period_end" if freq == "W" else "period_start": d.date(), "price": _num(v.value),
                                "n_obs": int(v.n_obs)} for d, v in agg.iterrows()],
            "note": "mean of observed days per period; isolated spikes excluded; empty periods have price null"}


# ---------------------------------------------------------------- analytics

def summary(key: SeriesKey, today: date | None = None) -> dict:
    data = load_series(key)
    s = data.series
    last_year = s[s.index > s.index[-1] - pd.Timedelta(days=365)]
    cov = A.coverage(s)
    changes = {}
    for days in (7, 30, 365):
        c = A.change_over(s, days)
        changes[f"{days}d"] = {k: (_num(v) if isinstance(v, float) else v) for k, v in c.items() if k != "days"}
    return {
        **key.label(), "source": data.source, "unit": data.unit,
        "latest": {"date": s.index[-1].date(), "price": _num(s.iloc[-1])},
        "freshness": _freshness(data.source, data.rows.price_date.iloc[-1].date(), today),
        "changes": changes,
        "moving_average": {"7d": _num(A.moving_average(s, 7).iloc[-1]), "30d": _num(A.moving_average(s, 30).iloc[-1])},
        "last_365d": {"min": _num(last_year.min()), "min_date": last_year.idxmin().date(),
                      "max": _num(last_year.max()), "max_date": last_year.idxmax().date(),
                      "mean": _num(last_year.mean()), "n_obs": int(len(last_year))},
        "coverage": {**cov.__dict__},
        "isolated_spikes_excluded": int(data.rows.isolated_spike.sum()),
    }


def trends(key: SeriesKey, freq: str = "W", date_from: date | None = None, date_to: date | None = None,
           ma_periods: int = 4) -> dict:
    if freq not in ("W", "M"):
        raise AnalyticsError("trends freq must be W or M")
    data = load_series(key, date_from, date_to)
    agg = A.resample(data.series, freq)
    v = agg.value
    ma = v.rolling(ma_periods, min_periods=1).mean()
    chg = A.pct_change(v)
    yoy = A.pct_change(v, 52 if freq == "W" else 12)
    points = [{"period_end" if freq == "W" else "period_start": d.date(), "price": _num(v[d]), "n_obs": int(agg.n_obs[d]),
               "pct_change": _num(chg[d]), "moving_average": _num(ma[d]) if pd.notna(v[d]) else None,
               "yoy_pct": _num(yoy[d])} for d in agg.index]
    return {**key.label(), "source": data.source, "unit": data.unit, "freq": freq, "moving_average_periods": ma_periods,
            "points": points}


def seasonality(key: SeriesKey) -> dict:
    data = load_series(key)
    prof = A.seasonal_profile(data.series)
    return {**key.label(), "source": data.source, "unit": data.unit,
            "method": "monthly mean / calendar-year mean x 100, averaged over full years (all 12 months observed)",
            "months": [{"month": int(r.month), "index_mean": _num(r.index_mean, 1), "index_min": _num(r.index_min, 1),
                        "index_max": _num(r.index_max, 1), "n_years": int(r.n_years)} for r in prof.itertuples()],
            "note": None if len(prof) else "fewer than 3 full years of data - no seasonal profile"}


def compare(keys: list[SeriesKey], freq: str = "W", date_from: date | None = None, date_to: date | None = None,
            today: date | None = None) -> dict:
    """Same-frequency aggregates for several series on one date axis, plus each one's latest value and freshness."""
    if not 2 <= len(keys) <= 6:
        raise AnalyticsError("compare needs 2 to 6 series")
    if len({k.price_type for k in keys}) > 1:
        raise AnalyticsError("compare series of one price type at a time (wholesale and retail are never mixed)")
    members, frames = [], {}
    for k in keys:
        data = load_series(k, date_from, date_to)
        if data.series.empty:
            raise AnalyticsError(f"no data for {k.commodity} @ {k.market} in the requested period", status=404)
        name = f"{k.commodity}@{k.market}"
        frames[name] = A.resample(data.series, freq).value
        members.append({"id": name, **k.label(), "source": data.source, "unit": data.unit,
                        "latest": {"date": data.series.index[-1].date(), "price": _num(data.series.iloc[-1])},
                        "freshness": _freshness(data.source, data.rows.price_date.iloc[-1].date(), today)})
    if len({m["unit"] for m in members}) > 1:
        raise AnalyticsError("series have different units and cannot be compared")
    table = pd.DataFrame(frames)
    period = "period_end" if freq == "W" else "period_start"
    return {"freq": freq, "series": members,
            "points": [{period: d.date(), **{c: _num(row[c]) for c in table.columns}} for d, row in table.iterrows()]}


# ---------------------------------------------------------------- detailed analysis (price in context, movers)

def insights(key: SeriesKey, today: date | None = None, years: int = 5) -> dict:
    """One series in its historical context: percentile of today's price, this month in other years, the
    year x month table and volatility. Computed on the whole history (old + live), isolated spikes left out."""
    data = load_series(key)
    s = data.series
    if s.empty:
        raise AnalyticsError(f"no usable prices for {key.commodity} @ {key.market}", status=404)
    pos = I.price_position(s, years)
    month = I.same_month_history(s)
    table = I.year_month_table(s)
    vol = I.volatility_by_year(s)
    rv = I.recent_volatility(s)
    return {
        **key.label(), "source": data.source, "unit": data.unit,
        "freshness": _freshness(data.source, data.rows.price_date.iloc[-1].date(), today),
        "history": {"first_date": s.index[0].date(), "last_date": s.index[-1].date(), "n_obs": int(len(s)),
                    "all_time_low": _num(s.min()), "all_time_low_date": s.idxmin().date(),
                    "all_time_high": _num(s.max()), "all_time_high_date": s.idxmax().date()},
        "position": {**{k: (_num(v, 1) if k == "percentile" else _num(v) if isinstance(v, float) else v)
                        for k, v in pos.items()}},
        "same_month": {"month": month["month"], "rank": month["rank"], "n_years": month["n_years"],
                       "vs_past_mean_pct": _num(month["vs_past_mean_pct"], 1),
                       "years": [{**y, "mean": _num(y["mean"])} for y in month["years"]]},
        "year_month": [{"year": int(r["year"]), "month": int(r["month"]), "mean": _num(r["mean"]),
                        "n_obs": int(r["n_obs"]), "index": _num(r["index"], 1)} for r in table.to_dict("records")],
        "volatility": {"by_year": [{"year": int(r.year), "volatility_pct": _num(r.volatility_pct, 1),
                                    "n_moves": int(r.n_moves)} for r in vol.itertuples()],
                       "recent": {k: (_num(v, 2) if isinstance(v, float) else v) for k, v in rv.items()}},
        "isolated_spikes_excluded": int(data.rows.isolated_spike.sum()),
        "method": {"position": f"share of observed prices in the last {years} years at or below the latest price",
                   "year_month": "monthly mean of observed days; index = month mean / mean of that year's observed months x 100",
                   "volatility": "standard deviation of week-to-week changes of the weekly (W-WED) mean, consecutive "
                                 f"observed weeks only; a year needs {I.MIN_WEEKLY_MOVES} moves"},
    }


MOVER_FIELDS = ["commodity__code", "commodity__name_en", "commodity__name_ur", "commodity__category", "source__code",
                "price_date", "min_price_std", "max_price_std", "avg_price_std", "fqp_price_std"]


def movers(market: str, price_type: str = "wholesale", today: date | None = None) -> dict:
    """Every active commodity at one market: latest price, change over 7 / 30 / 365 days and position in its
    52-week range. One query for the market; spikes are detected per series exactly as in `load_series` (the
    rule only looks at direct neighbours, so the 30-day padding before the window is enough)."""
    if not Market.objects.filter(code=market).exists():
        raise AnalyticsError(f"unknown market {market}", status=404)
    since = (pd.Timestamp(today or today_pkt()) - pd.Timedelta(days=365 + 3 + 30)).date()
    qs = (PriceObservation.objects.filter(market__code=market, price_type=price_type, price_date__gte=since,
                                          commodity__is_active=True)
          .exclude(quality_status=QualityStatus.INVALID).order_by("price_date"))
    df = pd.DataFrame.from_records(qs.values(*MOVER_FIELDS), columns=MOVER_FIELDS)
    rows, fresh_cache = [], {}
    if not df.empty:
        for c in PRICE_COLS:
            df[c] = pd.to_numeric(df[c], errors="coerce").astype("float64")
        df["price_date"] = pd.to_datetime(df["price_date"])
        df["price"] = A.representative_price(df)
        for (code, src), g in df.groupby(["commodity__code", "source__code"], sort=False):
            full = A.to_series(g, price_col="price")
            s = full[~A.isolated_spikes(full)]
            if s.empty:
                continue
            last = s.index[-1]
            year = s[s.index > last - pd.Timedelta(weeks=52)]
            ch = {f"{d}d": _num(A.change_over(s, d)["pct_change"], 1) for d in (7, 30, 365)}
            if src not in fresh_cache:
                fresh_cache[src] = DataSource.objects.get(code=src)
            srow = fresh_cache[src]
            f = compute_freshness(latest_observation_date=last.date(), today=today or today_pkt(),
                                  delayed_after_days=srow.delayed_after_days, stale_after_days=srow.stale_after_days)
            first = g.iloc[0]
            rows.append({"commodity": code, "name_en": first["commodity__name_en"], "name_ur": first["commodity__name_ur"],
                         "category": first["commodity__category"], "source": src,
                         "latest": {"date": last.date(), "price": _num(s.iloc[-1])},
                         "change_pct": ch,
                         "week52": {"low": _num(year.min()), "high": _num(year.max()), "n_obs": int(len(year)),
                                    "position": _num(I.range_position(float(year.min()), float(year.max()),
                                                                      float(s.iloc[-1])), 1)},
                         "freshness": {"status": f.status, "age_days": f.age_days}})
    rows.sort(key=lambda r: r["name_en"])
    return {"market": market, "price_type": price_type, "rows": rows,
            "note": "change = latest observed price vs the observation nearest to 7 / 30 / 365 days before it (null if "
                    "none within 3 days); isolated spikes excluded; position: 0 = 52-week low, 100 = 52-week high"}


# ---------------------------------------------------------------- market report (farmers / investors)

REPORT_CACHE_SECONDS = 6 * 3600
REPORT_FIELDS = ["commodity__code", "commodity__name_en", "commodity__name_ur", "commodity__category", "source__code",
                 "price_date", "min_price_std", "max_price_std", "avg_price_std", "fqp_price_std"]
CORRELATION_MAX = 15            # commodities in the correlation grid (best covered first)


def _market_panel(market: str, price_type: str) -> tuple[dict[str, pd.Series], dict[str, dict]]:
    """Every active commodity's analysis series at one market (full history, isolated spikes left out), in one query.
    A commodity published by several sources at one market keeps the source with the most rows (never mixed)."""
    qs = (PriceObservation.objects.filter(market__code=market, price_type=price_type, commodity__is_active=True)
          .exclude(quality_status=QualityStatus.INVALID).order_by("price_date"))
    df = pd.DataFrame.from_records(qs.values_list(*REPORT_FIELDS), columns=REPORT_FIELDS)
    series, meta = {}, {}
    if df.empty:
        return series, meta
    for c in PRICE_COLS:
        df[c] = pd.to_numeric(df[c], errors="coerce").astype("float64")
    df["price_date"] = pd.to_datetime(df["price_date"])
    df["price"] = A.representative_price(df)
    for code, g in df.groupby("commodity__code", sort=False):
        src = g.source__code.value_counts().index[0]
        g = g[g.source__code == src]
        full = A.to_series(g, price_col="price")
        s = full[~A.isolated_spikes(full)]
        if s.empty:
            continue
        series[code] = s
        r = g.iloc[0]
        meta[code] = {"commodity": code, "name_en": r.commodity__name_en, "name_ur": r.commodity__name_ur,
                      "category": r.commodity__category, "source": src}
    return series, meta


def market_report(market: str, price_type: str = "wholesale", today: date | None = None) -> dict:
    """Whole-market view for planning: seasonal calendar, growth vs risk, long-run growth and how commodities move
    together. Built from the full history of every commodity at the market; cached until new prices arrive."""
    from django.core.cache import cache
    from django.db.models import Max

    if not Market.objects.filter(code=market).exists():
        raise AnalyticsError(f"unknown market {market}", status=404)
    latest = (PriceObservation.objects.filter(market__code=market, price_type=price_type)
              .aggregate(m=Max("price_date"))["m"])
    if latest is None:
        raise AnalyticsError(f"no {price_type} prices at {market}", status=404)
    key = f"market_report:v1:{market}:{price_type}:{latest}:{today or today_pkt()}"
    hit = cache.get(key)
    if hit is not None:
        return hit

    series, meta = _market_panel(market, price_type)
    today_ = today or today_pkt()
    rows, sources = [], {}
    for code, s in series.items():
        prof = A.seasonal_profile(s)
        months = [{"month": int(r.month), "index": _num(r.index_mean, 1)} for r in prof.itertuples()]
        g5, g10 = I.growth_rate(s, 5), I.growth_rate(s, 10)
        moves = I.weekly_log_moves(s)
        recent = moves[moves.index > moves.index[-1] - pd.Timedelta(weeks=156)] if len(moves) else moves
        vol3 = float(recent.std() * 100) if len(recent) >= 78 else None
        src = sources.setdefault(meta[code]["source"], DataSource.objects.get(code=meta[code]["source"]))
        f = compute_freshness(latest_observation_date=s.index[-1].date(), today=today_,
                              delayed_after_days=src.delayed_after_days, stale_after_days=src.stale_after_days)
        best = max(prof.itertuples(), key=lambda r: r.index_mean) if len(prof) else None
        worst = min(prof.itertuples(), key=lambda r: r.index_mean) if len(prof) else None
        rows.append({**meta[code], "latest": {"date": s.index[-1].date(), "price": _num(s.iloc[-1])},
                     "first_date": s.index[0].date(), "n_obs": int(len(s)), "freshness": f.status,
                     "seasonal": {"months": months, "n_years": int(prof.n_years.max()) if len(prof) else 0,
                                  "dearest_month": int(best.month) if best else None,
                                  "cheapest_month": int(worst.month) if worst else None,
                                  "swing_pct": _num(best.index_mean - worst.index_mean, 1) if best else None},
                     "growth_5y_pct": _num(g5["pct_per_year"], 1), "growth_10y_pct": _num(g10["pct_per_year"], 1),
                     "volatility_3y_pct": _num(vol3, 1), "volatility_weeks": int(len(recent))})
    rows.sort(key=lambda r: r["name_en"])

    since = pd.Timestamp(today_) - pd.DateOffset(years=5)
    current = [r["commodity"] for r in rows if r["freshness"] != "stale"]
    cover = {c: int((I.weekly_log_moves(series[c]).index >= since).sum()) for c in current}
    from pipelines.forecasting.config import CORE_COMMODITIES   # the 7 headline commodities come first
    pick = sorted([c for c in current if cover[c] >= 100],
                  key=lambda c: (c not in CORE_COMMODITIES, -cover[c], c))[:CORRELATION_MAX]
    pick.sort(key=lambda c: meta[c]["name_en"])
    corr = I.move_correlation({c: series[c] for c in pick}, since=since, min_overlap=100) if pick else pd.DataFrame()
    out = {
        "market": market, "price_type": price_type, "latest_observation_date": latest, "generated_for": today_,
        "commodities": rows,
        "correlation": {"commodities": pick, "since": since.date(),
                        "matrix": [[_num(corr.loc[a, b], 2) for b in pick] for a in pick]},
        "method": {
            "seasonal": "monthly mean / that year's mean x 100, averaged over full years (same as /analytics/seasonality/)",
            "growth": "compound growth per year: mean of the last 365 days vs the 365 days ending 5 (10) years earlier; "
                      "each window needs 26 observations",
            "volatility": "standard deviation of week-to-week changes of the weekly (W-WED) mean over the last 156 weeks "
                          "(consecutive observed weeks only); needs 78 moves",
            "correlation": "correlation of week-to-week changes in the last 5 years, overlapping weeks only (>= 100); "
                           "moving together is not a cause",
        },
    }
    cache.set(key, out, REPORT_CACHE_SECONDS)
    return out


def series_report(key: SeriesKey, today: date | None = None) -> dict:
    """One commodity for planning: buy-and-hold returns by month, yearly ranges, drawdowns, weekly move distribution,
    the same commodity in other markets, and the gap between AMIS's min and max price (quality premium)."""
    data = load_series(key)
    s = data.series
    if s.empty:
        raise AnalyticsError(f"no usable prices for {key.commodity} @ {key.market}", status=404)
    st = I.storage_returns(s)
    yr = I.yearly_stats(s)
    dd = I.drawdown(s)
    dd10 = dd[dd.week_end > dd.week_end.iloc[-1] - pd.DateOffset(years=10)]
    dist = I.move_distribution(s)

    rows = data.rows[~data.rows.isolated_spike].copy()
    rows["spread_pct"] = (rows.max_price_std - rows.min_price_std) / rows.price * 100
    spread = rows.set_index("price_date").spread_pct.dropna()
    spread_m = spread.resample("MS").mean().dropna()
    spread_m = spread_m[spread_m.index > spread_m.index[-1] - pd.DateOffset(years=5)] if len(spread_m) else spread_m

    others = (PriceObservation.objects.filter(commodity__code=key.commodity, price_type=key.price_type,
                                              source__code=data.source)
              .exclude(quality_status=QualityStatus.INVALID).order_by().values_list("market__code", flat=True).distinct())
    weekly, markets = {}, []
    since = s.index[-1] - pd.DateOffset(years=3)
    for m in sorted(set(others)):
        try:
            d = data if m == key.market else load_series(SeriesKey(key.commodity, m, key.price_type, data.source))
        except AnalyticsError:
            continue
        w = A.resample(d.series[d.series.index > since], "W").value if len(d.series) else pd.Series(dtype=float)
        if w.notna().sum() < 26:
            continue
        weekly[m] = w
        markets.append(m)
    frame = pd.DataFrame(weekly)
    city_summary = []
    if len(markets) > 1:
        both = frame.dropna()
        cheapest = both.idxmin(axis=1) if len(both) else pd.Series(dtype=object)
        lowest = both.min(axis=1) if len(both) else pd.Series(dtype=float)
        for m in markets:
            gap = ((both[m] / lowest - 1) * 100) if len(both) else pd.Series(dtype=float)
            city_summary.append({"market": m, "mean": _num(frame[m].mean()),
                                 "share_cheapest_pct": _num((cheapest == m).mean() * 100, 1) if len(both) else None,
                                 "mean_gap_vs_cheapest_pct": _num(gap.mean(), 1) if len(both) else None,
                                 "weeks_compared": int(len(both))})

    return {
        **key.label(), "source": data.source, "unit": data.unit,
        "freshness": _freshness(data.source, data.rows.price_date.iloc[-1].date(), today),
        "storage": [{"month": int(r.month), "hold": int(r.hold), "mean_pct": _num(r.mean_pct, 1),
                     "median_pct": _num(r.median_pct, 1), "share_up": _num(r.share_up, 0), "n_years": int(r.n_years)}
                    for r in st.itertuples()],
        "yearly": [{"year": int(r.year), "mean": _num(r.mean), "min": _num(r.min), "max": _num(r.max),
                    "n_obs": int(r.n_obs)} for r in yr.itertuples()],
        "drawdown": {"points": [{"week_end": r.week_end.date(), "price": _num(r.price), "peak": _num(r.peak),
                                 "drawdown_pct": _num(r.drawdown_pct, 1)} for r in dd10.itertuples()],
                     "worst_pct": _num(dd.drawdown_pct.min(), 1),
                     "worst_week": dd.loc[dd.drawdown_pct.idxmin(), "week_end"].date() if dd.drawdown_pct.notna().any() else None,
                     "current_pct": _num(dd.drawdown_pct.dropna().iloc[-1], 1) if dd.drawdown_pct.notna().any() else None},
        "moves": {**dist, "percentiles": {k: _num(v, 1) for k, v in dist.get("percentiles", {}).items()},
                  "share_up": _num(dist.get("share_up"), 1), "share_flat": _num(dist.get("share_flat"), 1)},
        "cities": {"markets": markets, "summary": city_summary,
                   "points": [{"week_end": d.date(), **{m: _num(row[m]) for m in markets}} for d, row in frame.iterrows()]},
        "min_max_spread": {"points": [{"month": d.date(), "spread_pct": _num(v, 1)} for d, v in spread_m.items()],
                           "median_pct": _num(spread.median(), 1) if len(spread) else None},
        "method": {
            "storage": "buy at a calendar month's average, sell k months later at that month's average; all years with "
                       "both months observed; the current (partial) month is left out. Past pattern, ignores storage "
                       "cost and losses",
            "drawdown": "weekly average below its highest weekly average so far",
            "moves": "week-to-week % change of the weekly average, consecutive observed weeks only",
            "cities": "weekly averages, last 3 years; gap = % above the cheapest market that week",
            "min_max_spread": "(AMIS max - min) / FQP per day, monthly mean, last 5 years",
        },
    }


def decomposition(key: SeriesKey, today: date | None = None) -> dict:
    """STL split of the weekly price into trend, seasonal pattern and the rest (statsmodels; see insights.stl_decompose)."""
    data = load_series(key)
    out = I.stl_decompose(data.series)
    return {
        **key.label(), "source": data.source, "unit": data.unit,
        "freshness": _freshness(data.source, data.rows.price_date.iloc[-1].date(), today),
        "ok": out["ok"], "note": out["note"], "weeks": out["weeks"], "bridged_weeks": out["bridged_weeks"],
        "from": out["from"], "to": out["to"],
        "trend_strength": _num(out["trend_strength"], 3), "seasonal_strength": _num(out["seasonal_strength"], 3),
        "seasonal_range": _num(out["seasonal_range"]),
        "points": [{**p, "price": _num(p["price"]), "trend": _num(p["trend"]), "seasonal": _num(p["seasonal"]),
                    "remainder": _num(p["remainder"])} for p in out["points"]],
        "method": f"STL (statsmodels, robust, period {I.STL_PERIOD} weeks, seasonal_deg 0) of the weekly (W-WED) mean over the last "
                  f"{I.STL_YEARS} years; gaps of up to {I.STL_MAX_BRIDGE_WEEKS} weeks bridged by a straight line for the "
                  "calculation only (never shown as prices); a longer gap ends the window; isolated spikes excluded",
    }
