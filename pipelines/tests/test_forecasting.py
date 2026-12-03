"""Forecasting library: data rules, leakage, splits, metrics, baselines, gate and registry. SYNTHETIC data only."""

from datetime import date

import numpy as np
import pandas as pd
import pytest

from pipelines.forecasting import config as C
from pipelines.forecasting.baselines import baseline_predictions
from pipelines.forecasting.data import (anchor, fit_climatology, scope_series, serving_gate, to_wide,
                                        weekly_from_observations, weekly_weather)
from pipelines.forecasting.evaluate import metrics_table, pairs_table, walk_forward_predict
from pipelines.forecasting.features import build_frame, feature_columns
from pipelines.forecasting.metrics import mae, mase, rmse, smape, summarise
from pipelines.forecasting.registry import load_metadata, production_pointer, promote, promotion_gate, save_metadata
from pipelines.forecasting.splits import walk_forward, train_mask

WEEKS = pd.date_range("2018-01-03", "2024-12-25", freq="W-WED")


def synthetic_wide(seed=0, series=("tomato|lahore_amis", "wheat|multan_amis")) -> pd.DataFrame:
    rng = np.random.default_rng(seed)
    cols = {}
    for i, s in enumerate(series):
        t = np.arange(len(WEEKS))
        cols[s] = 50 * (1 + i) * np.exp(0.002 * t + 0.2 * np.sin(2 * np.pi * t / 52) + rng.normal(0, 0.03, len(t)))
    wide = pd.DataFrame(cols, index=WEEKS)
    wide.iloc[10:13, 0] = np.nan                      # a gap
    return wide


def synthetic_weather() -> pd.DataFrame:
    days = pd.date_range("2008-01-01", "2024-12-31", freq="D")
    rows = []
    for city in C.CITIES:
        doy = days.day_of_year.to_numpy()
        rows.append(pd.DataFrame({"city": city, "weather_date": days, "temp_mean_c": 25 + 10 * np.sin(2 * np.pi * doy / 365),
                                  "precipitation_mm": np.where(doy % 9 == 0, 5.0, 0.0)}))
    return pd.concat(rows, ignore_index=True)


# ----------------------------------------------------------------------------------------------- data
def test_weekly_rules_invalid_spike_gap():
    days = pd.to_datetime(["2024-01-04", "2024-01-05", "2024-01-06", "2024-01-08", "2024-01-09", "2024-01-25"])
    obs = pd.DataFrame({"commodity": "tomato", "market": "lahore_amis", "city": "lahore", "price_date": days,
                        "quality_status": ["valid", "valid", "invalid", "valid", "suspect", "valid"],
                        "fqp_price_std": [10.0, 30.0, 999.0, 10.0, 12.0, 11.0]})
    # 10 -> 30 -> 10 within 7 days and neighbours agree: isolated spike, excluded; 999 invalid, never used
    w = weekly_from_observations(obs)
    by_week = w.set_index("week_end")
    assert by_week.loc["2024-01-10", "price"] == pytest.approx((10 + 10 + 12) / 3)   # Thu 4 .. Wed 10
    assert by_week.loc["2024-01-10", "n_obs"] == 3
    assert np.isnan(by_week.loc["2024-01-17", "price"]) and by_week.loc["2024-01-17", "n_obs"] == 0  # gap stays a gap
    assert by_week.loc["2024-01-31", "price"] == 11.0


def test_anchor_is_last_observed_and_ages():
    wide = pd.DataFrame({"s": [1.0, np.nan, np.nan, 4.0]}, index=pd.date_range("2024-01-03", periods=4, freq="W-WED"))
    value, age = anchor(wide)
    assert value["s"].tolist() == [1.0, 1.0, 1.0, 4.0]
    assert age["s"].tolist() == [0, 1, 2, 0]


def test_scope_and_serving_gate():
    assert len(scope_series()) == 21
    wide = synthetic_wide()
    last = {"tomato|lahore_amis": date(2024, 12, 24), "wheat|multan_amis": date(2024, 8, 2)}
    gate = {g.series: g for g in serving_gate(wide, last, as_of=date(2024, 12, 26))}
    assert gate["tomato|lahore_amis"].passes
    assert not gate["wheat|multan_amis"].passes and "since 2024-08-02" in gate["wheat|multan_amis"].reason
    assert gate["rice_irri|lahore_amis"].reason == "no AMIS data for this market"


def test_weekly_weather_and_train_only_climatology():
    ww = weekly_weather(synthetic_weather())
    assert ("lahore", "precip_mm") in ww.columns
    until = pd.Timestamp("2022-12-28")
    clim = fit_climatology(ww, until)
    changed = ww.copy()
    changed.loc[changed.index > until] += 100.0               # later weather must not change the climatology
    pd.testing.assert_frame_equal(clim, fit_climatology(changed, until))


# ----------------------------------------------------------------------------------------------- leakage
def test_features_use_only_the_past():
    wide, ww = synthetic_wide(), weekly_weather(synthetic_weather())
    cutoff = pd.Timestamp("2023-06-07")
    base = build_frame(wide, horizons=(1, 4), wweather=ww)
    future = wide.copy()
    future.loc[future.index > cutoff] *= 3.0                  # scramble everything after the cutoff
    ww_future = ww.copy()
    ww_future.loc[ww_future.index > cutoff] += 50.0
    changed = build_frame(future, horizons=(1, 4), wweather=ww_future)
    cols = feature_columns(with_weather=True) + ["anchor"]
    a = base[base.origin <= cutoff].set_index(["series", "origin", "horizon"])[cols].sort_index()
    b = changed[changed.origin <= cutoff].set_index(["series", "origin", "horizon"])[cols].sort_index()
    pd.testing.assert_frame_equal(a, b)                        # features at origins <= cutoff are unchanged
    # ... while targets after the cutoff did change (the test really scrambled something)
    t = base.set_index(["series", "origin", "horizon"]).target
    t2 = changed.set_index(["series", "origin", "horizon"]).target
    assert not np.allclose(t.loc[t.index.get_level_values(1) == cutoff], t2.loc[t2.index.get_level_values(1) == cutoff])


def test_target_is_log_ratio_to_anchor():
    wide = synthetic_wide()
    f = build_frame(wide, horizons=(2,))
    r = f[(f.series == "wheat|multan_amis") & (f.origin == pd.Timestamp("2020-01-01"))].iloc[0]
    assert r.y_true == pytest.approx(wide.loc["2020-01-15", "wheat|multan_amis"])
    assert r.target == pytest.approx(np.log(r.y_true / r.anchor))


# ----------------------------------------------------------------------------------------------- splits
def test_folds_and_train_mask():
    folds = walk_forward(WEEKS, first_origin="2023-01-04", every=4)
    assert folds[0].start == pd.Timestamp("2023-01-04") and len(folds[0].test_origins) == 4
    assert folds[1].start == pd.Timestamp("2023-02-01")
    origins = pd.Series(WEEKS)
    m = train_mask(origins, 4, folds[0], train_from="2019-01-02")
    used = origins[m]
    assert used.max() + pd.Timedelta(weeks=4) <= folds[0].start          # targets known at refit time
    assert used.min() >= pd.Timestamp("2019-01-02")


def test_walk_forward_never_trains_on_unknown_targets():
    wide = synthetic_wide()
    frame = build_frame(wide, horizons=(1, 4))
    folds = walk_forward(wide.index, first_origin="2024-01-03", every=4)[:3]
    seen = []

    class Spy:
        def __init__(self, h):
            self.h = h

        def fit(self, X, y):
            seen.append((self.h, X.index))
            return self

        def predict(self, X):
            return np.zeros(len(X))

    pred = walk_forward_predict(frame, folds, Spy, ["lag_1"], horizons=(1, 4))
    for (h, idx), fold in zip(seen, [f for f in folds for _ in (1, 4)]):
        assert (frame.loc[idx, "target_week"] <= fold.start).all()
    test_rows = frame.origin.isin({o for f in folds for o in f.test_origins})
    assert pred[test_rows].notna().any() and pred[~test_rows].isna().all()
    assert np.allclose(pred[test_rows].dropna(), frame.loc[pred[test_rows].dropna().index, "anchor"])   # exp(0) * anchor


# ----------------------------------------------------------------------------------------------- metrics / baselines
def test_metric_values_by_hand():
    y, yhat, naive = [100, 200], [110, 180], [90, 220]
    assert mae(y, yhat) == 15 and rmse(y, yhat) == pytest.approx(np.sqrt((100 + 400) / 2))
    assert smape(y, yhat) == pytest.approx((20 / 210 + 40 / 380) / 2 * 100)
    assert mase(y, yhat, naive) == pytest.approx(15 / 15)


def test_summarise_scores_identical_pairs():
    pairs = pd.DataFrame({"horizon": [1, 1, 1], "y_true": [10.0, 10.0, 10.0], "naive": [12.0, 8.0, 10.0],
                          "m": [11.0, np.nan, 10.0]})
    s = summarise(pairs, ["m"]).set_index("model")
    assert s.loc["m", "n"] == 2 and s.loc["naive", "n"] == 2          # the row without "m" is dropped for both
    assert s.loc["m", "mase"] == pytest.approx(0.5 / 1.0)


def test_baselines():
    wide = synthetic_wide()
    frame = build_frame(wide, horizons=(4,))
    b = baseline_predictions(frame, wide)
    i = frame.index[(frame.series == "wheat|multan_amis") & (frame.origin == pd.Timestamp("2021-06-02"))][0]
    s = wide["wheat|multan_amis"]
    assert b.loc[i, "naive"] == pytest.approx(s.loc["2021-06-02"])
    assert b.loc[i, "seasonal_naive"] == pytest.approx(s.loc[pd.Timestamp("2021-06-30") - pd.Timedelta(weeks=52)])
    assert b.loc[i, "ma4"] == pytest.approx(s.loc["2021-05-12":"2021-06-02"].mean())


def test_metrics_table_runs_end_to_end():
    wide = synthetic_wide()
    frame = build_frame(wide, horizons=(1, 2))
    folds = walk_forward(wide.index, first_origin="2024-06-05")
    preds = baseline_predictions(frame, wide)
    pairs = pairs_table(frame, folds, {c: preds[c] for c in preds})
    table = metrics_table(pairs, ["seasonal_naive", "ma4"])
    naive_rows = table[table.model == "naive"]
    assert set(table.group) == {"all", "perishable", "staple"} and np.allclose(naive_rows.mase, 1.0)


# ----------------------------------------------------------------------------------------------- gate / registry
def test_promotion_gate():
    good = {1: {"mase": 0.9, "mae": 5.0}, 2: {"mase": 0.95, "mae": 7.0}, 4: {"mase": 0.97, "mae": 9.0}}
    assert promotion_gate(good).passed
    bad = {**good, 4: {"mase": 1.02, "mae": 9.0}}
    r = promotion_gate(bad)
    assert not r.passed and "h=4" in r.reasons[0]
    prod = {1: {"mase": 0.8, "mae": 4.0}, 2: {"mase": 0.9, "mae": 7.0}, 4: {"mase": 0.9, "mae": 9.0}}
    r2 = promotion_gate(good, prod)
    assert not r2.passed and "h=1" in r2.reasons[0]               # 5.0 > 4.0 * 1.02


def test_registry_round_trip_and_explicit_promotion(tmp_path):
    meta = {"name": "xgb_global", "version": "v1", "family": "xgboost", "horizons": [1, 2, 4], "features": ["lag_1"],
            "data_snapshot_sha256": "x" * 64, "train_from": "2019-01-02", "trained_until": "2024-12-25",
            "metrics_by_horizon": {"1": {"mase": 0.9, "mae": 5}, "2": {"mase": 0.9, "mae": 6}, "4": {"mase": 0.95, "mae": 8}},
            "code_commit": "abc1234"}
    save_metadata(tmp_path, meta)
    assert load_metadata(tmp_path, "xgb_global", "v1")["family"] == "xgboost"
    assert promote(tmp_path, "xgb_global", "v1", by="test").passed
    assert production_pointer(tmp_path)["version"] == "v1"
    worse = {**meta, "version": "v2", "metrics_by_horizon": {**meta["metrics_by_horizon"], "4": {"mase": 1.1, "mae": 8}}}
    save_metadata(tmp_path, worse)
    assert not promote(tmp_path, "xgb_global", "v2", by="test").passed
    assert production_pointer(tmp_path)["version"] == "v1"           # never silently replaced (rule 8)
    with pytest.raises(ValueError, match="metadata missing"):
        save_metadata(tmp_path, {"name": "x", "version": "y"})
