"""Chronos-3 small LoRA (experimental, notebook 04i): training / validation examples never cross the cutoff, gaps
stay NaN. No weights are downloaded here."""

import numpy as np
import pandas as pd

from pipelines.forecasting.models import chronos3_ft as T


def wide():
    idx = pd.date_range("2014-01-01", periods=600, freq="W-WED")
    a = np.linspace(50, 150, 600)
    a[300:305] = np.nan
    return pd.DataFrame({"tomato|lahore_amis": a, "onion|lahore_amis": a * 2}, index=idx)


def test_examples_never_use_a_target_after_their_limit():
    w = wide()
    cutoff = w.index[500]
    train, val = T.split_for_cutoff(w, cutoff)
    val_start = cutoff - pd.Timedelta(weeks=T.VALIDATION_WEEKS)
    for win, limit in ((train, val_start), (val, cutoff)):
        assert len(win.contexts) > 0 and win.targets.shape[1] == T.PREDICTION_LENGTH
        for o, tgt in zip(win.origins, win.targets):
            weeks = pd.date_range(o + pd.Timedelta(weeks=1), periods=T.PREDICTION_LENGTH, freq="W-WED")
            assert np.isnan(tgt[weeks > limit]).all()        # nothing after the limit is a label
    assert max(train.origins) < val_start <= min(val.origins)
    assert min(train.origins) >= pd.Timestamp(T.TRAIN_FROM)


def test_gaps_stay_missing_and_contexts_end_at_the_origin():
    w = wide()
    win = T.make_windows(w, None, w.index[320], w.index[330])
    pick = [k for k, (sid, o) in enumerate(zip(win.series, win.origins))
            if sid == "tomato|lahore_amis" and o == w.index[310]]
    assert len(pick) == 1
    ctx = win.contexts[pick[0]]
    assert ctx[-1] == np.float32(w.loc[w.index[310], "tomato|lahore_amis"])   # context ends at the origin
    assert np.isnan(ctx).sum() == 5                                           # the 5-week gap is kept, never filled
    assert all(not np.isnan(c[-1]) for c in win.contexts)                     # every example starts from a price
