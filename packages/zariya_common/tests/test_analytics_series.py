"""Analytics functions against small hand-computed fixtures."""

import math

import numpy as np
import pandas as pd
import pytest

from zariya_common.analytics import series as A


def s(values, start="2026-01-01", dates=None):
    idx = pd.DatetimeIndex(dates) if dates is not None else pd.date_range(start, periods=len(values), freq="D")
    return pd.Series(values, index=idx, dtype="float64")


def test_representative_price_prefers_fqp_then_avg_then_mid():
    df = pd.DataFrame({"fqp_price_std": [10, None, None], "avg_price_std": [99, 20, None],
                       "min_price_std": [1, 1, 28], "max_price_std": [3, 3, 32]})
    assert A.representative_price(df).tolist() == [10.0, 20.0, 30.0]


def test_to_series_sorts_and_rejects_duplicate_dates():
    df = pd.DataFrame({"price_date": ["2026-01-02", "2026-01-01"], "fqp_price_std": [2.0, 1.0]})
    assert A.to_series(df).tolist() == [1.0, 2.0]
    with pytest.raises(ValueError):
        A.to_series(pd.DataFrame({"price_date": ["2026-01-01"] * 2, "fqp_price_std": [1.0, 2.0]}))


def test_weekly_buckets_end_on_wednesday_and_keep_empty_weeks():
    # Thu 2026-01-01 .. Wed 2026-01-07 is one W-WED week; next week empty; then one value on Wed 2026-01-21.
    x = s([10, 20, 30], dates=["2026-01-01", "2026-01-07", "2026-01-21"])
    w = A.resample(x, "W")
    assert [d.strftime("%a %Y-%m-%d") for d in w.index] == ["Wed 2026-01-07", "Wed 2026-01-14", "Wed 2026-01-21"]
    assert w.value.iloc[0] == 15 and math.isnan(w.value.iloc[1]) and w.value.iloc[2] == 30
    assert w.n_obs.tolist() == [2, 0, 1]


def test_pct_change_does_not_bridge_gaps():
    x = s([100, 110, np.nan, 121])
    assert A.pct_change(x).round(6).tolist()[1] == 10.0
    assert math.isnan(A.pct_change(x).iloc[3])


def test_moving_average_is_calendar_based():
    x = s([10, 20, 30], dates=["2026-01-01", "2026-01-02", "2026-01-10"])
    ma = A.moving_average(x, 7)
    assert ma.tolist() == [10.0, 15.0, 30.0]  # 2026-01-10 window (01-04..01-10) holds only itself


def test_change_over_uses_nearest_earlier_observation_within_tolerance():
    x = s([100, 125], dates=["2026-01-01", "2026-01-09"])
    c = A.change_over(x, days=7, tolerance_days=3)       # target 01-02, accepts 12-30..01-02 -> 01-01
    assert c["from_value"] == 100 and c["pct_change"] == 25.0 and c["abs_change"] == 25.0
    assert A.change_over(x, days=30)["pct_change"] is None


def test_seasonal_profile_uses_full_years_only():
    idx = pd.date_range("2020-01-01", "2023-06-30", freq="D")
    month_level = {m: 100 + (20 if m == 1 else 0) for m in range(1, 13)}   # January 20 above other months
    x = pd.Series([month_level[d.month] for d in idx], index=idx, dtype="float64")
    p = A.seasonal_profile(x).set_index("month")
    assert p.n_years.unique().tolist() == [3]                 # 2023 is partial -> excluded
    year_mean = (120 + 11 * 100) / 12
    assert p.loc[1, "index_mean"] == pytest.approx(120 / year_mean * 100)
    assert p.loc[7, "index_mean"] == pytest.approx(100 / year_mean * 100)


def test_seasonal_profile_needs_min_years():
    assert A.seasonal_profile(s([1.0] * 400)).empty


def test_year_over_year():
    idx = pd.date_range("2025-01-01", "2026-01-31", freq="D")
    x = pd.Series(np.where(idx.year == 2026, 110.0, 100.0), index=idx)
    y = A.year_over_year(x)
    assert y.loc["2026-01-01", "yoy_pct"] == pytest.approx(10.0)
    assert math.isnan(y.loc["2025-06-01", "yoy_pct"])


def test_isolated_spikes_real_patterns():
    # onion Faisalabad 2022-12-26..2023-01-03 (PKR/kg FQP) — the 47.5 is isolated
    x = s([185, 182.5, 175, 175, 47.5, 182.5, 187, 187.5],
          dates=["2022-12-26", "2022-12-27", "2022-12-28", "2022-12-29", "2022-12-30", "2022-12-31", "2023-01-02", "2023-01-03"])
    assert A.isolated_spikes(x).tolist() == [False, False, False, False, True, False, False, False]


def test_isolated_spikes_ignores_level_shifts_and_far_neighbours():
    shift = s([100, 100, 200, 200, 200])                       # a real level shift: not a spike
    assert not A.isolated_spikes(shift).any()
    far = s([100, 300, 100], dates=["2026-01-01", "2026-01-02", "2026-01-20"])   # next neighbour 18 days away
    assert not A.isolated_spikes(far).any()


def test_coverage_counts():
    x = s([1, 2, 3], dates=["2018-12-26", "2019-01-01", "2019-01-03"])
    c = A.coverage(x)
    assert (c.n_obs, c.calendar_days, c.longest_gap_days, c.n_obs_since_2019) == (3, 9, 5, 2)
    assert c.share_days_observed_since_2019 == pytest.approx(2 / 3, abs=1e-4)


def test_naive_errors_by_hand():
    x = s([100, 110, 121, 100])
    e = A.naive_errors(x, [1, 2]).set_index("horizon")
    assert e.loc[1, "mae"] == pytest.approx((10 + 11 + 21) / 3)
    assert e.loc[2, "n"] == 2 and e.loc[2, "mae"] == pytest.approx((21 + 10) / 2)
