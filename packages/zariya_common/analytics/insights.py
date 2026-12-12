"""Detailed-analysis helpers shared by notebooks and the Django analytics API (one implementation, same numbers).

All functions take an *analysis series* (observed values only, isolated spikes already left out - see
`series.py`) and never fill gaps. Every result says how many observations or years it rests on, so the UI can
show "based on N years" instead of implying more certainty than the data has.

- `price_position`: where the latest price sits in the last N years of observed prices (percentile).
- `same_month_history`: this calendar month's average in every year (so "Dec 2026 vs other Decembers").
- `year_month_table`: monthly mean for every year x month (heatmap), plus each month's index vs its year.
- `volatility_by_year`: how much the weekly price moves week to week, per calendar year.
- `range_position`: 0-100 position of a value between a window's low and high.
"""

from __future__ import annotations

import numpy as np
import pandas as pd

from zariya_common.analytics.series import WEEK_RULE

# A year's volatility is reported only when it has this many week-to-week moves (about half a year).
MIN_WEEKLY_MOVES = 26


def percentile_rank(values: pd.Series, x: float) -> float | None:
    """Share of `values` at or below `x`, in percent (100 = highest ever seen in the window)."""
    v = values.dropna()
    if v.empty:
        return None
    return float((v <= x).mean() * 100)


def range_position(low: float | None, high: float | None, x: float | None) -> float | None:
    """0 = at the window's low, 100 = at its high; None when the window is flat or missing."""
    if low is None or high is None or x is None or not np.isfinite([low, high, x]).all() or high <= low:
        return None
    return float(min(max((x - low) / (high - low) * 100, 0.0), 100.0))


def price_position(s: pd.Series, years: int = 5) -> dict:
    """Latest price against every observed price in the last `years` years (by the latest date)."""
    if s.empty:
        return {"years": years, "latest_date": None, "latest": None, "percentile": None, "window_from": None,
                "n_obs": 0, "low": None, "low_date": None, "high": None, "high_date": None, "median": None}
    last = s.index[-1]
    w = s[s.index > last - pd.DateOffset(years=years)]
    return {"years": years, "latest_date": last.date(), "latest": float(s.iloc[-1]),
            "percentile": percentile_rank(w, float(s.iloc[-1])), "window_from": w.index[0].date(), "n_obs": int(len(w)),
            "low": float(w.min()), "low_date": w.idxmin().date(), "high": float(w.max()), "high_date": w.idxmax().date(),
            "median": float(w.median())}


def same_month_history(s: pd.Series) -> dict:
    """Mean of the latest observation's calendar month in every year that has it. The current year is month to
    date. `rank` = 1 for the dearest year; `vs_past_mean_pct` compares this year with the mean of earlier years."""
    if s.empty:
        return {"month": None, "years": [], "vs_past_mean_pct": None, "rank": None, "n_years": 0}
    month, year = s.index[-1].month, s.index[-1].year
    m = s[s.index.month == month]
    g = m.groupby(m.index.year).agg(["mean", "count"])
    rows = [{"year": int(y), "mean": float(r["mean"]), "n_obs": int(r["count"]), "to_date": int(y) == year}
            for y, r in g.iterrows()]
    past = g[g.index < year]["mean"]
    cur = float(g.loc[year, "mean"]) if year in g.index else None
    vs = (cur / float(past.mean()) - 1) * 100 if cur is not None and len(past) else None
    rank = int((g["mean"] > cur).sum() + 1) if cur is not None else None
    return {"month": int(month), "years": rows, "vs_past_mean_pct": vs, "rank": rank, "n_years": int(len(g))}


def year_month_table(s: pd.Series) -> pd.DataFrame:
    """One row per (year, month) with observations: mean, n_obs and `index` = month mean / that year's mean of
    observed months x 100 (so colour shows the within-year pattern, not inflation). Columns:
    year, month, mean, n_obs, index."""
    if s.empty:
        return pd.DataFrame(columns=["year", "month", "mean", "n_obs", "index"])
    g = s.groupby([s.index.year, s.index.month]).agg(["mean", "count"])
    g.index.names = ["year", "month"]
    t = g.reset_index().rename(columns={"count": "n_obs"})
    t["index"] = t["mean"] / t.groupby("year")["mean"].transform("mean") * 100
    return t


def weekly_log_moves(s: pd.Series) -> pd.Series:
    """Week-to-week log changes of the W-WED weekly mean, only between consecutive observed weeks (a gap of one
    or more empty weeks is not bridged). Indexed by the later week's end."""
    w = s.resample(WEEK_RULE).mean()
    prev = w.shift(1)
    moves = np.log(w / prev)
    return moves.dropna()


def volatility_by_year(s: pd.Series, min_moves: int = MIN_WEEKLY_MOVES) -> pd.DataFrame:
    """Per calendar year: standard deviation of week-to-week changes (percent, log-based) and the number of moves.
    Years with fewer than `min_moves` moves get volatility NaN. Columns: year, volatility_pct, n_moves."""
    m = weekly_log_moves(s)
    if m.empty:
        return pd.DataFrame(columns=["year", "volatility_pct", "n_moves"])
    g = m.groupby(m.index.year).agg(["std", "count"])
    out = pd.DataFrame({"year": g.index.astype(int), "volatility_pct": g["std"].to_numpy() * 100,
                        "n_moves": g["count"].to_numpy().astype(int)})
    out.loc[out.n_moves < min_moves, "volatility_pct"] = np.nan
    return out.reset_index(drop=True)


def recent_volatility(s: pd.Series, weeks: int = 52) -> dict:
    """Volatility of the last `weeks` weeks against the median of all earlier full-enough years."""
    m = weekly_log_moves(s)
    if m.empty:
        return {"weeks": weeks, "volatility_pct": None, "n_moves": 0, "typical_pct": None, "ratio": None}
    recent = m[m.index > m.index[-1] - pd.Timedelta(weeks=weeks)]
    vol = float(recent.std() * 100) if len(recent) >= MIN_WEEKLY_MOVES else None
    by_year = volatility_by_year(s[s.index <= recent.index[0]] if len(recent) else s)
    typical = by_year.volatility_pct.dropna()
    typ = float(typical.median()) if len(typical) else None
    return {"weeks": weeks, "volatility_pct": vol, "n_moves": int(len(recent)), "typical_pct": typ,
            "ratio": vol / typ if vol is not None and typ else None}


# ---------------------------------------------------------------- market report (farmers / investors)

HOLD_MONTHS = (1, 2, 3, 6)
MOVE_BINS = list(range(-30, 31, 5))          # weekly % move histogram edges; the outer bins collect the tails


def growth_rate(s: pd.Series, years: int = 5, min_obs: int = 26) -> dict:
    """Compound yearly growth: mean of the last 365 days vs the mean of the 365 days ending `years` years
    earlier. Both windows need `min_obs` observations (26 = half a year of weekly prices)."""
    out = {"years": years, "pct_per_year": None, "from_mean": None, "to_mean": None, "n_from": 0, "n_to": 0}
    if s.empty:
        return out
    last = s.index[-1]
    to = s[s.index > last - pd.Timedelta(days=365)]
    end_from = last - pd.DateOffset(years=years)
    fr = s[(s.index > end_from - pd.Timedelta(days=365)) & (s.index <= end_from)]
    out.update(n_from=int(len(fr)), n_to=int(len(to)))
    if len(fr) >= min_obs and len(to) >= min_obs and fr.mean() > 0:
        out.update(from_mean=float(fr.mean()), to_mean=float(to.mean()),
                   pct_per_year=float(((to.mean() / fr.mean()) ** (1 / years) - 1) * 100))
    return out


def yearly_stats(s: pd.Series) -> pd.DataFrame:
    """Per calendar year: mean, min, max and number of observations. Columns: year, mean, min, max, n_obs."""
    if s.empty:
        return pd.DataFrame(columns=["year", "mean", "min", "max", "n_obs"])
    g = s.groupby(s.index.year).agg(["mean", "min", "max", "count"]).rename(columns={"count": "n_obs"})
    g.index.name = "year"
    return g.reset_index()


def storage_returns(s: pd.Series, holds: tuple[int, ...] = HOLD_MONTHS) -> pd.DataFrame:
    """Buy in calendar month m (monthly mean), sell k months later: % change across all years where both months
    were observed. The month of the latest observation is partial and left out. Columns: month, hold, mean_pct,
    median_pct, share_up, n_years."""
    cols = ["month", "hold", "mean_pct", "median_pct", "share_up", "n_years"]
    if s.empty:
        return pd.DataFrame(columns=cols)
    m = s.resample("MS").mean()
    m = m[m.index < s.index[-1].to_period("M").to_timestamp()]
    rows = []
    for k in holds:
        r = (m.shift(-k) / m - 1).dropna() * 100
        for month, g in r.groupby(r.index.month):
            rows.append({"month": int(month), "hold": k, "mean_pct": float(g.mean()), "median_pct": float(g.median()),
                         "share_up": float((g > 0).mean() * 100), "n_years": int(len(g))})
    return pd.DataFrame(rows, columns=cols)


def drawdown(s: pd.Series) -> pd.DataFrame:
    """Weekly (W-WED) mean, its running peak and the % below that peak. Empty weeks stay empty.
    Columns: week_end, price, peak, drawdown_pct."""
    w = s.resample(WEEK_RULE).mean()
    peak = w.cummax()
    return pd.DataFrame({"week_end": w.index, "price": w.to_numpy(), "peak": peak.to_numpy(),
                         "drawdown_pct": ((w / peak - 1) * 100).to_numpy()})


def move_distribution(s: pd.Series, edges: list[int] = MOVE_BINS) -> dict:
    """Histogram of week-to-week % moves (consecutive observed weeks only) and its percentiles."""
    moves = (np.exp(weekly_log_moves(s)) - 1) * 100
    if moves.empty:
        return {"n": 0, "bins": [], "percentiles": {}}
    clipped = moves.clip(edges[0] - 1e-9, edges[-1] + 1e-9)
    full = [-np.inf, *edges, np.inf]
    counts = pd.cut(clipped, full, right=False).value_counts(sort=False).to_numpy()
    bins = [{"from": None if np.isinf(a) else a, "to": None if np.isinf(b) else b, "count": int(c)}
            for a, b, c in zip(full[:-1], full[1:], counts)]
    q = moves.quantile([0.05, 0.25, 0.5, 0.75, 0.95])
    return {"n": int(len(moves)), "bins": bins, "percentiles": {f"p{int(k * 100)}": float(v) for k, v in q.items()},
            "share_up": float((moves > 0).mean() * 100), "share_flat": float((moves == 0).mean() * 100)}


def move_correlation(series: dict[str, pd.Series], since: pd.Timestamp | None = None, min_overlap: int = 100) -> pd.DataFrame:
    """Correlation of week-to-week moves between series (pairwise, overlapping observed weeks only). Pairs with
    fewer than `min_overlap` common weeks are NaN. Square DataFrame indexed and columned by series name."""
    moves = {k: weekly_log_moves(v) for k, v in series.items()}
    if since is not None:
        moves = {k: v[v.index >= since] for k, v in moves.items()}
    frame = pd.DataFrame(moves)
    return frame.corr(min_periods=min_overlap)
