"""Production inference: save -> promote -> load -> forecast for every model family (SYNTHETIC data only)."""

import numpy as np
import pandas as pd
import pytest

from pipelines.forecasting import registry
from pipelines.forecasting.features import build_frame, feature_columns
from pipelines.forecasting.inference import InferenceError, complete_weeks, load_forecaster
from pipelines.tests.test_forecasting import synthetic_wide

GOOD = {"1": {"mase": 0.9, "mae": 1.0}, "2": {"mase": 0.9, "mae": 1.0}, "4": {"mase": 0.9, "mae": 1.0}}


def meta(family, features=()):
    return {"name": f"{family}_global", "version": "v1", "family": family, "horizons": [1, 2, 4],
            "features": list(features), "data_snapshot_sha256": "0" * 64, "train_from": "2019-01-02",
            "trained_until": "2024-12-25", "metrics_by_horizon": GOOD, "code_commit": "test"}


def publish(root, metadata):
    registry.save_metadata(root, metadata)
    assert registry.promote(root, metadata["name"], metadata["version"], by="test").passed
    return registry.model_dir(root, metadata["name"], metadata["version"])


def train_xgb_fixture(root, wide):
    from pipelines.forecasting.models import xgb

    feats = feature_columns(with_weather=False)
    frame = build_frame(wide, horizons=(1, 2, 4))
    frame = frame[frame.target.notna()]
    models = {h: xgb.XGBDirect(h, n_estimators=20).fit(frame[frame.horizon == h][feats], frame[frame.horizon == h].target.to_numpy())
              for h in (1, 2, 4)}
    xgb.save(models, publish(root, meta("xgboost", feats)))


def test_nothing_promoted_means_no_model(tmp_path):
    assert load_forecaster(tmp_path) is None


def test_xgb_round_trip(tmp_path):
    pytest.importorskip("xgboost")
    wide = synthetic_wide()
    train_xgb_fixture(tmp_path, wide)
    f = load_forecaster(tmp_path)
    out = f.forecast(wide, "tomato|lahore_amis", [1, 4])
    last = wide["tomato|lahore_amis"].iloc[-1]
    assert set(out) == {1, 4} and all(0.5 * last < v < 2 * last for v in out.values())
    with pytest.raises(InferenceError) as e:
        f.forecast(wide, "tomato|lahore_amis", [8])
    assert e.value.code == "bad_horizon"


def test_stale_anchor_is_refused(tmp_path):
    pytest.importorskip("xgboost")
    wide = synthetic_wide()
    train_xgb_fixture(tmp_path, wide)
    gappy = wide.copy()
    gappy.iloc[-6:, 0] = np.nan                         # nothing observed in the last 6 weeks
    with pytest.raises(InferenceError) as e:
        load_forecaster(tmp_path).forecast(gappy, "tomato|lahore_amis", [1])
    assert e.value.code == "series_not_served"


def test_arima_round_trip(tmp_path):
    pytest.importorskip("statsmodels")
    import json

    from pipelines.forecasting.models.arima import fit_params

    wide = synthetic_wide(series=("tomato|lahore_amis",))
    spec = fit_params(wide)
    d = publish(tmp_path, meta("arima"))
    (d / "arima_spec.json").write_text(json.dumps(spec), encoding="utf-8")
    out = load_forecaster(tmp_path).forecast(wide, "tomato|lahore_amis", [1, 2, 4])
    assert len(out) == 3 and all(np.isfinite(v) and v > 0 for v in out.values())


def test_rnn_round_trip(tmp_path):
    pytest.importorskip("torch")
    from pipelines.forecasting.models import rnn

    wide = synthetic_wide()
    model, cfg = rnn.fit_final(wide, epochs=2, hidden=8, device="cpu")
    rnn.save(model, cfg, publish(tmp_path, meta("gru")))
    f = load_forecaster(tmp_path)
    a = f.forecast(wide, "wheat|multan_amis", [1, 2, 4])
    b = f.forecast(wide, "wheat|multan_amis", [1, 2, 4])
    assert a == b and all(v > 0 for v in a.values())


def test_complete_weeks_drops_the_running_week():
    wide = synthetic_wide()
    cut = complete_weeks(wide, pd.Timestamp("2024-06-07").date())        # a Friday
    assert cut.index[-1] == pd.Timestamp("2024-06-05")
