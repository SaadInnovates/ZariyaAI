"""Correction (stacking) model over Chronos-3 small: leak-free training windows and that a systematic bias is learnt.
A fake 'Chronos' is used (q50 = 10 % above the truth) - nothing is downloaded."""

import numpy as np
import pandas as pd
import pytest

from pipelines.forecasting.features import build_frame
from pipelines.forecasting.models import correction as K
from pipelines.forecasting.splits import walk_forward
from pipelines.tests.test_forecasting import synthetic_wide

FAST = {"n_estimators": 60, "learning_rate": 0.1}


def fake_chronos(frame: pd.DataFrame, folds) -> pd.DataFrame:
    origins = {o for f in folds for o in f.test_origins}
    rows = frame[frame.origin.isin(origins)]
    truth = rows.y_true.fillna(rows.anchor)
    return pd.DataFrame({"series": rows.series, "origin": rows.origin, "horizon": rows.horizon,
                         "q10": truth * 1.0, "q50": truth * 1.10, "q90": truth * 1.2})


@pytest.fixture
def setup():
    wide = synthetic_wide()
    folds = walk_forward(wide.index, first_origin=str(wide.index[-48].date()))
    frame = build_frame(wide, horizons=(1, 4))
    return frame, folds, K.correction_frame(frame, fake_chronos(frame, folds))


def test_training_never_sees_a_target_after_the_fold_starts(setup, monkeypatch):
    frame, folds, cf = setup
    seen = []
    from pipelines.forecasting.models import xgb

    class Spy(xgb.XGBDirect):
        def fit(self, X, y):
            seen.append(X.index)
            return super().fit(X, y)

    monkeypatch.setattr(xgb, "XGBDirect", Spy)
    out, log = K.walk_forward_correction(cf, folds, params=FAST, min_train=50)
    fits = [l for l in log if l["corrected"]]
    assert fits, "the test should exercise at least one fit"
    starts = {f.number: f.start for f in folds}
    for l, idx in zip(fits, seen):
        assert cf.loc[idx, "target_week"].max() <= starts[l["fold"]]


def test_a_systematic_bias_is_learnt(setup):
    frame, folds, cf = setup
    out, log = K.walk_forward_correction(cf, folds, params=FAST, min_train=50)
    late = cf.index[cf.origin.isin(folds[-1].test_origins) & cf.y_true.notna()]
    raw_err = (cf.loc[late, "q50"] / cf.loc[late, "y_true"] - 1).abs().mean()
    cor_err = (out.loc[late, "q50"] / cf.loc[late, "y_true"] - 1).abs().mean()
    assert raw_err == pytest.approx(0.10, abs=1e-6) and cor_err < 0.03
    assert (out.loc[late, "q10"] <= out.loc[late, "q90"]).all()


def test_too_little_history_keeps_chronos_unchanged(setup):
    frame, folds, cf = setup
    out, log = K.walk_forward_correction(cf, folds[:1], params=FAST, min_train=10**9)
    rows = cf.origin.isin(folds[0].test_origins) & cf.q50.notna()
    assert np.allclose(out.loc[rows, "q50"], cf.loc[rows, "q50"]) and not any(l["corrected"] for l in log)
