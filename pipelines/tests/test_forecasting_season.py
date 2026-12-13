"""ADR-0015: seasons, the season-aware serving gate, the per-series accuracy check and stable ids. SYNTHETIC data."""

from datetime import date

import numpy as np
import pandas as pd
import pytest

from pipelines.forecasting import config as C
from pipelines.forecasting.data import last_complete_week, serving_gate
from pipelines.forecasting.inference import Forecaster
from pipelines.forecasting.season import months_label, season_profile, week_of_year

WEEKS = pd.date_range("2009-01-07", "2026-12-30", freq="W-WED")
WINTER = set(range(1, 18)) | set(range(45, 53))          # Nov–Apr: what AMIS publishes for e.g. carrot


def seasonal_col(weeks=WINTER, seed=0) -> pd.Series:
    rng = np.random.default_rng(seed)
    values = 40 * np.exp(rng.normal(0, 0.05, len(WEEKS)))
    keep = np.array([week_of_year(t) in weeks for t in WEEKS])
    return pd.Series(np.where(keep, values, np.nan), index=WEEKS)


def gate_for(col: pd.Series, as_of: date, last: date):
    wide = pd.DataFrame({"carrot|lahore_amis": col.loc[:pd.Timestamp(as_of)]})
    out = {g.series: g for g in serving_gate(wide, {"carrot|lahore_amis": last}, as_of, commodities=["carrot"])}
    return out["carrot|lahore_amis"]


# ------------------------------------------------------------------------------------------- season profile
def test_profile_finds_the_season_and_names_its_months():
    p = season_profile(seasonal_col(), date(2026, 12, 3))
    assert p.seasonal and p.years == 8
    assert p.in_season == frozenset(WINTER)
    assert p.months() == "Nov–Apr"
    assert p.contains(pd.Timestamp("2026-12-02")) and not p.contains(pd.Timestamp("2026-07-01"))


def test_profile_is_leak_free():
    as_of = date(2026, 6, 3)
    col = seasonal_col()
    later = col.copy()
    later.loc[pd.Timestamp(as_of) + pd.Timedelta(days=1):] = 99.0      # prices after as_of, also in the off-season
    assert season_profile(col, as_of) == season_profile(later, as_of)


def test_all_year_series_and_short_history_are_not_seasonal():
    full = season_profile(seasonal_col(weeks=set(range(1, 53))), date(2026, 12, 3))
    assert not full.seasonal and full.months() == "" and full.contains(pd.Timestamp("2026-07-01"))
    short = season_profile(seasonal_col().loc["2024-06-01":], date(2026, 12, 3))     # 2 complete years only
    assert not short.seasonal and short.years == 2


def test_months_label_wraps_and_splits():
    assert months_label(frozenset(range(10, 23))) == "Mar–May"
    two = frozenset(set(range(1, 9)) | set(range(27, 36)))
    assert months_label(two) == "Jan–Feb, Jul–Aug"


# ------------------------------------------------------------------------------------------- serving gate
def test_in_season_coverage_lets_a_seasonal_series_pass():
    g = gate_for(seasonal_col(), date(2026, 12, 3), date(2026, 12, 2))
    assert g.passes and g.status == "ok" and g.seasonal and g.season == "Nov–Apr"
    assert g.recent_share == pytest.approx(1.0) and g.horizons == (1, 2, 4, 8, 12)   # Feb is still in season


def test_out_of_season_is_its_own_status():
    g = gate_for(seasonal_col(), date(2026, 7, 2), date(2026, 4, 29))
    assert not g.passes and g.status == "out_of_season" and g.horizons == ()
    assert g.reason == "out of season: AMIS usually publishes it Nov–Apr"


def test_horizons_past_the_season_end_are_not_served():
    as_of = date(2026, 4, 16)                         # origin Wed 2026-04-15 = week 16; weeks 17 in, 18 and 20 out
    assert week_of_year(last_complete_week(as_of)) == 16
    g = gate_for(seasonal_col(), as_of, date(2026, 4, 15))
    assert g.passes and g.horizons == (1,)


def test_season_started_but_no_price_yet():
    g = gate_for(seasonal_col().loc[:"2026-04-29"], date(2026, 11, 19), date(2026, 4, 29))
    assert not g.passes and g.status == "unavailable"
    assert "no AMIS price yet this season" in g.reason


def test_all_year_series_keep_the_old_coverage_rule():
    col = seasonal_col(weeks=set(range(1, 53)))
    col.loc["2025-06-01":"2026-01-31"] = np.nan       # a long gap in a series that is published all year
    g = gate_for(col, date(2026, 12, 3), date(2026, 12, 2))
    assert not g.passes and not g.seasonal and "of the weeks in the last 104 weeks observed" in g.reason


# ------------------------------------------------------------------------------------------- per-series check
def forecaster(series_metrics):
    return Forecaster(metadata={"name": "m", "horizons": [1, 2, 4], "family": "foundation"}, impl=None,
                      series_metrics=series_metrics)


def test_per_series_check():
    sm = {"carrot|lahore_amis": {"1": {"mase": 0.8, "n": 40}, "2": {"mase": 1.02, "n": 40}, "4": {"mase": 0.7, "n": 9}}}
    ok, why = forecaster(sm).allowed_horizons("carrot|lahore_amis", [1, 2, 4])
    assert ok == [1] and why == {2: "not_better_than_naive", 4: "too_few_checks"}
    ok, why = forecaster(sm).allowed_horizons("radish|lahore_amis", [1, 2])
    assert ok == [] and why == {1: "not_evaluated", 2: "not_evaluated"}


def test_models_without_series_metrics_serve_core_commodities_only():
    ok, _ = forecaster(None).allowed_horizons("tomato|lahore_amis", [1, 2, 4])
    assert ok == [1, 2, 4]
    ok, why = forecaster(None).allowed_horizons("carrot|lahore_amis", [1, 2, 4])
    assert ok == [] and set(why.values()) == {"not_evaluated"}


# ------------------------------------------------------------------------------------------- ids and groups
def test_core_ids_are_unchanged_and_other_ids_are_stable():
    assert [C.commodity_index(c) for c in C.CORE_COMMODITIES] == list(range(7))
    radish = C.commodity_index("radish")
    assert radish >= 7 and radish == C.commodity_index("radish")


def test_groups_follow_the_catalog_category():
    assert C.group_of("tomato") == "perishable" and C.group_of("sugar") == "staple"
    assert C.group_of("radish") == "perishable" and C.group_of("guava") == "perishable"
    assert C.group_of("mash") == "staple" and C.group_of("jaggery") == "staple"
    assert C.group_of("not_in_seed", "fruit") == "perishable"


def test_series_metrics_file_content():
    from pipelines.forecasting.evaluate import series_metrics, series_served_count

    rng = np.random.default_rng(1)
    rows = []
    for sid, noise in (("carrot|lahore_amis", 0.2), ("radish|lahore_amis", 3.0)):
        for h in (1, 2, 4, 8):
            for i in range(30):
                y = 100 + rng.normal(0, 5)
                rows.append({"series": sid, "horizon": h, "y_true": y, "naive": y + rng.normal(0, 5),
                             "m": y + rng.normal(0, 5 * noise)})
    sm = series_metrics(pd.DataFrame(rows), "m")
    assert set(sm) == {"carrot|lahore_amis", "radish|lahore_amis"} and set(sm["carrot|lahore_amis"]) == {"1", "2", "4", "8"}
    assert sm["carrot|lahore_amis"]["1"]["n"] == 30 and sm["carrot|lahore_amis"]["1"]["mase"] < 1
    assert sm["radish|lahore_amis"]["4"]["mase"] > 1
    assert series_served_count(sm) == {"1": 1, "2": 1, "4": 1, "8": 1}
    ok, _ = Forecaster({"name": "m", "horizons": [1, 2, 4, 8, 12]}, None, sm).allowed_horizons("radish|lahore_amis", [1, 2, 4])
    assert ok == []
