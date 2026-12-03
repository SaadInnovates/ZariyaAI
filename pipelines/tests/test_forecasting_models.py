"""Model wrappers on SYNTHETIC series: they run, and forecasts at an origin never depend on later data."""

import numpy as np
import pandas as pd
import pytest

from pipelines.forecasting.evaluate import walk_forward_predict
from pipelines.forecasting.features import build_frame, feature_columns
from pipelines.forecasting.splits import walk_forward
from pipelines.tests.test_forecasting import synthetic_wide

CUTOFF = pd.Timestamp("2024-03-27")


def scrambled(wide):
    w = wide.copy()
    w.loc[w.index > CUTOFF] *= 2.5
    return w


def test_xgb_runs_and_ignores_the_future():
    pytest.importorskip("xgboost")
    from pipelines.forecasting.models.xgb import XGBDirect

    wide = synthetic_wide()
    folds = [f for f in walk_forward(wide.index, first_origin="2024-01-03") if f.start <= CUTOFF][-2:]
    feats = feature_columns(with_weather=False)
    make = lambda h: XGBDirect(h, n_estimators=30)  # noqa: E731
    f1 = build_frame(wide, horizons=(1, 4))
    f2 = build_frame(scrambled(wide), horizons=(1, 4))
    p1 = walk_forward_predict(f1, folds, make, feats, horizons=(1, 4)).dropna()
    p2 = walk_forward_predict(f2, folds, make, feats, horizons=(1, 4)).dropna()
    p1 = p1[f1.loc[p1.index, "origin"] <= CUTOFF]               # later test origins may (rightly) see later data
    assert len(p1) > 0
    assert np.allclose(p1.to_numpy(), p2.loc[p1.index].to_numpy())


def test_arima_runs_and_ignores_the_future():
    pytest.importorskip("statsmodels")
    from pipelines.forecasting.models.arima import attach, walk_forward_arima

    wide = synthetic_wide(series=("tomato|lahore_amis",))
    folds = [f for f in walk_forward(wide.index, first_origin="2024-01-03") if f.start <= CUTOFF][-1:]
    a = walk_forward_arima(wide, folds, horizons=(1, 4))
    b = walk_forward_arima(scrambled(wide), folds, horizons=(1, 4))
    assert len(a) == len(folds[0].test_origins) * 2
    early = a.origin <= CUTOFF                                  # later test origins may (rightly) see later data
    assert early.sum() > 0
    pd.testing.assert_frame_equal(a[early], b[early])
    frame = build_frame(wide, horizons=(1, 4))
    mapped = attach(frame, a, "arima")
    assert mapped.notna().sum() == len(a)


def test_rnn_runs_and_ignores_the_future():
    pytest.importorskip("torch")
    from pipelines.forecasting.models.rnn import walk_forward_rnn

    wide = synthetic_wide()
    folds = [f for f in walk_forward(wide.index, first_origin="2024-01-03") if f.start <= CUTOFF][-1:]
    a, log = walk_forward_rnn(wide, folds, horizons=(1, 4), epochs=3, hidden=8, device="cpu")
    b, _ = walk_forward_rnn(scrambled(wide), folds, horizons=(1, 4), epochs=3, hidden=8, device="cpu")
    assert len(a) > 0 and log
    early = a.origin <= CUTOFF
    assert np.allclose(a[early].gru.to_numpy(), b[early].gru.to_numpy(), rtol=1e-5)
