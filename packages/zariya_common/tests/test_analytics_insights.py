"""Detailed-analysis helpers: hand-checkable values on small synthetic series."""

import numpy as np
import pandas as pd
import pytest

from zariya_common.analytics import insights as I


def daily(start, values):
    return pd.Series(np.asarray(values, dtype="float64"), index=pd.date_range(start, periods=len(values), freq="D"))


def test_percentile_and_range_position():
    v = pd.Series([1.0, 2.0, 3.0, 4.0])
    assert I.percentile_rank(v, 3.0) == 75.0
    assert I.percentile_rank(pd.Series(dtype=float), 1.0) is None
    assert I.range_position(10, 20, 15) == 50.0
    assert I.range_position(10, 20, 25) == 100.0
    assert I.range_position(10, 10, 10) is None


def test_price_position_uses_only_the_window():
    s = daily("2015-01-01", np.arange(1, 4000))       # rising: the latest is the highest
    s.iloc[0] = 1e6                                    # far outside a 5-year window
    p = I.price_position(s, years=5)
    assert p["percentile"] == 100.0 and p["high"] == s.iloc[-1]
    assert p["window_from"] > s.index[0].date()
    assert p["high"] < 1e6


def test_same_month_history_ranks_this_year():
    idx = pd.to_datetime(["2023-12-05", "2024-12-05", "2025-12-05", "2026-11-30", "2026-12-03"])
    s = pd.Series([100.0, 120.0, 80.0, 50.0, 110.0], index=idx)
    m = I.same_month_history(s)
    assert m["month"] == 12 and m["n_years"] == 4
    assert m["rank"] == 2                              # 2024 (120) is dearer
    assert m["vs_past_mean_pct"] == pytest.approx((110 / 100 - 1) * 100)
    assert m["years"][-1] == {"year": 2026, "mean": 110.0, "n_obs": 1, "to_date": True}


def test_year_month_index_is_relative_to_its_year():
    idx = pd.to_datetime(["2024-01-10", "2024-02-10", "2025-01-10", "2025-02-10"])
    t = I.year_month_table(pd.Series([50.0, 150.0, 100.0, 300.0], index=idx))
    assert list(t["index"]) == [50.0, 150.0, 50.0, 150.0]     # same pattern despite prices doubling
    assert set(t.columns) == {"year", "month", "mean", "n_obs", "index"}


def test_volatility_does_not_bridge_gaps():
    weeks = pd.date_range("2024-01-03", periods=60, freq="W-WED")
    s = pd.Series(100.0, index=weeks)
    s.iloc[1::2] = 110.0                               # alternating 100/110 -> constant |move|
    m = I.weekly_log_moves(s)
    assert len(m) == 59
    gap = s.drop(weeks[10])                            # an empty week: the two moves around it vanish
    assert len(I.weekly_log_moves(gap)) == 57
    v = I.volatility_by_year(s)
    assert v.loc[v.year == 2024, "volatility_pct"].iloc[0] == pytest.approx(np.log(1.1) * 100, rel=0.05)
    assert np.isnan(v.loc[v.year == 2025, "volatility_pct"].iloc[0])    # 8 moves < 26


def test_recent_volatility_compares_with_earlier_years():
    weeks = pd.date_range("2019-01-02", "2026-12-09", freq="W-WED")
    rng = np.random.default_rng(0)
    calm = np.exp(np.cumsum(rng.normal(0, 0.02, len(weeks))))
    calm[-52:] = calm[-53] * np.exp(np.cumsum(rng.normal(0, 0.08, 52)))
    r = I.recent_volatility(pd.Series(100 * calm, index=weeks))
    assert r["ratio"] > 2 and r["n_moves"] == 52


def test_growth_rate_is_compound_per_year():
    days = pd.date_range("2018-01-01", "2026-12-31", freq="D")
    s = pd.Series(100.0 * (1.1 ** ((days - days[0]).days / 365.25)), index=days)
    g = I.growth_rate(s, 5)
    assert g["pct_per_year"] == pytest.approx(10.0, abs=0.3)
    assert I.growth_rate(s[-200:], 5)["pct_per_year"] is None          # no data 5 years back


def test_storage_returns_and_partial_month():
    idx = pd.to_datetime(["2024-04-10", "2024-07-10", "2025-04-10", "2025-07-10", "2026-04-10", "2026-07-02"])
    s = pd.Series([20.0, 30.0, 20.0, 18.0, 25.0, 99.0], index=idx)
    r = I.storage_returns(s, holds=(3,))
    apr = r[(r.month == 4) & (r.hold == 3)].iloc[0]
    assert apr.n_years == 2                                             # Jul 2026 is the partial latest month
    assert apr.mean_pct == pytest.approx((50 + -10) / 2) and apr.share_up == 50.0


def test_drawdown_and_distribution():
    weeks = pd.date_range("2024-01-03", periods=5, freq="W-WED")
    s = pd.Series([100.0, 120.0, 90.0, 60.0, 130.0], index=weeks)
    d = I.drawdown(s)
    assert list(d.drawdown_pct.round(1)) == [0.0, 0.0, -25.0, -50.0, 0.0]
    dist = I.move_distribution(s)
    assert dist["n"] == 4 and sum(b["count"] for b in dist["bins"]) == 4
    assert dist["bins"][0]["from"] is None and dist["bins"][-1]["to"] is None     # tails: -50 % and +117 %
    assert dist["bins"][0]["count"] == 1 and dist["bins"][-1]["count"] == 1


def test_move_correlation_needs_overlap():
    weeks = pd.date_range("2020-01-01", periods=200, freq="W-WED")
    rng = np.random.default_rng(1)
    a = pd.Series(100 * np.exp(np.cumsum(rng.normal(0, 0.05, 200))), index=weeks)
    c = I.move_correlation({"a": a, "b": a * 2, "short": a[:50]}, min_overlap=100)
    assert c.loc["a", "b"] == pytest.approx(1.0)
    assert np.isnan(c.loc["a", "short"])


def test_stl_finds_trend_and_season_and_bridges_only_short_gaps():
    weeks = pd.date_range("2021-01-06", periods=260, freq="W-WED")
    t = np.arange(260)
    rng = np.random.default_rng(3)
    s = pd.Series(100 + 0.2 * t + 20 * np.sin(2 * np.pi * t / 52) + rng.normal(0, 1, 260), index=weeks)
    s.iloc[100:102] = np.nan                                  # a 2-week gap: bridged
    out = I.stl_decompose(s, years=5)
    assert out["ok"] and out["bridged_weeks"] == 2
    assert out["seasonal_strength"] > 0.9 and out["trend_strength"] > 0.9
    assert out["seasonal_range"] == pytest.approx(40, rel=0.15)
    gap = [p for p in out["points"] if p["bridged"]]
    assert len(gap) == 2 and all(p["price"] is None for p in gap)          # bridged weeks never shown as prices


def test_stl_uses_only_the_latest_stretch_after_a_long_gap():
    weeks = pd.date_range("2021-01-06", periods=260, freq="W-WED")
    s = pd.Series(100 + 10 * np.sin(2 * np.pi * np.arange(260) / 52), index=weeks)
    s.iloc[200:210] = np.nan                                  # 10 weeks missing near the end
    out = I.stl_decompose(s, years=5)
    assert not out["ok"] and out["weeks"] == 50 and "104 weeks" in out["note"]
