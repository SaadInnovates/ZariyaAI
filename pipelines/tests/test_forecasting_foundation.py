"""Zero-shot foundation models (Chronos / TimesFM): context building, walk-forward alignment, no look-ahead, and
the serving round trip. A FAKE predictor stands in for the pretrained weights - nothing is downloaded here."""

import numpy as np
import pandas as pd
import pytest

from pipelines.forecasting import config as C
from pipelines.forecasting import experiment as X
from pipelines.forecasting import registry
from pipelines.forecasting.features import build_frame
from pipelines.forecasting.inference import InferenceError, load_forecaster
from pipelines.forecasting.models import foundation as F
from pipelines.forecasting.models.arima import attach
from pipelines.forecasting.splits import walk_forward
from pipelines.tests.test_forecasting import synthetic_wide


class LastValue:
    """Fake model: every quantile = last context value * (1 + 0.01 * step); records what it saw."""

    def __init__(self):
        self.seen = []

    def __call__(self, contexts, steps):
        self.seen.extend(contexts)
        out = np.empty((len(contexts), steps, len(F.QUANTILES)))
        for i, c in enumerate(contexts):
            last = c[~np.isnan(c)][-1]
            for s in range(steps):
                out[i, s] = [last * (1 + 0.01 * (s + 1)) * f for f in (0.95, 1.0, 1.05)]
        return out


def test_only_apache_checkpoints_are_candidates():
    assert set(F.models_of("chronos")) == {"chronos3_mini", "chronos3_small", "chronos2"}
    assert F.models_of("timesfm") == ["timesfm25"]
    assert F.models_of("tirex2") == ["tirex2"] and F.MODELS["tirex2"]["repo"] == "NX-AI/TiRex-2"
    assert not any("timesfm-3" in m["repo"] for m in F.MODELS.values())      # TimesFM 3.0: non-production licence
    assert all(X.family_of(n) == "foundation" for n in F.MODELS)


def test_timesfm3_is_benchmark_only():
    """TimesFM 3.0 weights are non-commercial: scored for comparison, never a candidate (ADR-0014)."""
    assert "timesfm3" in F.BENCHMARK_ONLY and "timesfm3" not in F.MODELS
    assert F.models_of("timesfm3") == ["timesfm3"]                         # loadable for the benchmark notebook
    assert "non-commercial" in F.BENCHMARK_ONLY["timesfm3"]["licence"]
    assert not set(F.BENCHMARK_ONLY) & set(F.MODELS)


def test_benchmark_only_model_can_never_be_promoted(tmp_path):
    with pytest.raises(ValueError, match="benchmark-only"):
        registry.promote(tmp_path, "timesfm3", "v1", by="test", force_reason="owner override")


def test_context_ends_at_last_observation_and_never_after_origin():
    idx = pd.date_range("2024-01-03", periods=10, freq="W-WED")
    s = pd.Series([1, 2, np.nan, 4, 5, 6, np.nan, np.nan, 9, 10], index=idx, dtype="float64")
    ctx, lag = F.context_at(s, idx[7])                    # origin week 8: weeks 7-8 have no price
    assert lag == 2 and ctx[-1] == 6 and len(ctx) == 6 and np.isnan(ctx[2])    # interior gap kept as NaN
    ctx, lag = F.context_at(s, idx[9], context_weeks=3)  # only the last 3 weeks are kept
    assert lag == 0 and np.isnan(ctx[0]) and ctx[1:].tolist() == [9.0, 10.0]
    gone = s.copy()
    gone.iloc[3:] = np.nan
    assert F.context_at(gone, idx[9]) is None             # last price 6 weeks before the origin: not served


def test_lagged_context_uses_the_right_step():
    idx = pd.date_range("2024-01-03", periods=60, freq="W-WED")
    wide = pd.DataFrame({"tomato|lahore_amis": np.linspace(50, 80, 60)}, index=idx)
    wide.iloc[-2:, 0] = np.nan                            # origin = last week, last price 2 weeks earlier
    out = F.forecast_many(LastValue(), wide, [idx[-1]], horizons=(1, 4))
    last = wide.iloc[-3, 0]
    got = out.set_index("horizon").q50
    assert got[1] == pytest.approx(last * 1.03) and got[4] == pytest.approx(last * 1.06)     # steps lag + h


def test_walk_forward_aligns_with_the_frame_and_has_no_lookahead():
    wide = synthetic_wide()
    folds = walk_forward(wide.index)[-3:]
    fake = LastValue()
    long = F.walk_forward_foundation(wide, folds, fake)
    origins = {o for f in folds for o in f.test_origins}
    assert set(long.origin) == origins and set(long.horizon) == set(C.EVALUATED_HORIZONS)
    assert not long.duplicated(["series", "origin", "horizon"]).any()
    assert (long.q10 <= long.q50).all() and (long.q50 <= long.q90).all()
    # every context the model saw is a prefix of the series that ends at or before its origin
    latest = max(origins)
    assert all(len(c) <= wide.index.get_loc(latest) + 1 for c in fake.seen)
    frame = build_frame(wide)
    pred = attach(frame, long.rename(columns={"q50": "chronos3_mini"}), "chronos3_mini")
    assert pred.notna().sum() == len(long)


def test_final_fit_and_serving_round_trip(tmp_path, monkeypatch):
    monkeypatch.setattr(F, "resolve_revision", lambda repo: "abc123")
    monkeypatch.setattr(F, "load_predictor", lambda name, revision=None, device=None, batch_size=256: LastValue())
    wide = synthetic_wide()
    d = registry.model_dir(tmp_path, "chronos3_mini", "v1")
    extra = X.fit_final("chronos3_mini", wide, None, d)
    assert extra["foundation"]["revision"] == "abc123" and extra["foundation"]["repo"] == "amazon/chronos-3-mini"
    good = {h: {"mase": 0.9, "mae": 1.0} for h in ("1", "2", "4")}
    registry.save_metadata(tmp_path, {"name": "chronos3_mini", "version": "v1", "family": "foundation",
                                      "horizons": [1, 2, 4], "metrics_by_horizon": good, "code_commit": "test",
                                      "data_snapshot_sha256": "0" * 64, "trained_until": "2024-12-25", **extra})
    assert registry.promote(tmp_path, "chronos3_mini", "v1", by="test").passed
    f = load_forecaster(tmp_path)
    sid = "tomato|lahore_amis"
    out = f.forecast(wide, sid, [1, 2, 4])
    last = wide[sid].dropna().iloc[-1]
    assert out[1] == pytest.approx(last * 1.01) and out[4] == pytest.approx(last * 1.04)
    point, interval = f.forecast_with_interval(wide, sid, [1, 2, 4])          # the 80 % range = [q10, q90]
    assert point == out
    assert interval[4] == (pytest.approx(last * 1.04 * 0.95), pytest.approx(last * 1.04 * 1.05))
    gappy = wide.copy()
    gappy.iloc[-6:, gappy.columns.get_loc(sid)] = np.nan
    with pytest.raises(InferenceError) as e:
        f.forecast(gappy, sid, [1])
    assert e.value.code == "series_not_served"


def test_promotion_compares_with_production_rescored_on_the_same_pairs(tmp_path):
    base = {"code_commit": "t", "data_snapshot_sha256": "0" * 64, "trained_until": "2024-12-25", "horizons": [1, 2, 4],
            "family": "xgboost", "features": [], "train_from": "2019-01-02"}
    old = {h: {"mase": 0.95, "mae": 5.0} for h in ("1", "2", "4")}          # stored, from other (easier) pairs
    new = {h: {"mase": 0.60, "mae": 8.0} for h in ("1", "2", "4")}          # candidate on this run's pairs
    registry.save_metadata(tmp_path, {**base, "name": "xgb_from2008", "version": "v1", "metrics_by_horizon": old})
    assert registry.promote(tmp_path, "xgb_from2008", "v1", by="t").passed
    registry.save_metadata(tmp_path, {**base, "name": "chronos3_mini", "version": "v2", "metrics_by_horizon": new})
    assert not registry.promote(tmp_path, "chronos3_mini", "v2", by="t").passed               # MAE 8 vs stored 5
    rescored = {h: {"mase": 0.95, "mae": 12.0} for h in ("1", "2", "4")}  # production on the SAME pairs
    assert registry.promote(tmp_path, "chronos3_mini", "v2", by="t", production_metrics=rescored).passed
    assert registry.production_pointer(tmp_path)["name"] == "chronos3_mini"


def test_one_predictor_call_per_origin(monkeypatch):
    """A model that shares information inside a batch (Chronos-3 cross-learning) must never get two origins at once."""
    calls = []
    real = F.forecast_many
    monkeypatch.setattr(F, "forecast_many", lambda p, w, origins, *a, **k: calls.append(list(origins)) or real(p, w, origins, *a, **k))
    wide = synthetic_wide()
    folds = walk_forward(wide.index)[-2:]
    F.walk_forward_foundation(wide, folds, LastValue())
    assert calls and all(len(c) == 1 for c in calls)
    assert len(calls) == sum(len(f.test_origins) for f in folds)


def test_chronos_is_called_without_cross_learning(monkeypatch):
    torch = pytest.importorskip("torch")
    chronos = pytest.importorskip("chronos")
    seen = {}

    class FakePipe:
        def predict_quantiles(self, inputs, prediction_length, quantile_levels, **kw):
            seen.update(kw)
            q = [torch.ones(1, prediction_length, len(quantile_levels)) for _ in inputs]
            return q, None

    monkeypatch.setattr(chronos.BaseChronosPipeline, "from_pretrained", classmethod(lambda cls, *a, **k: FakePipe()))
    out = F.load_predictor("chronos3_small", "rev", device="cpu")([np.ones(10)], 3)
    assert out.shape == (1, 3, len(F.QUANTILES)) and seen["cross_learning"] is False
