"""Chronos-3 small LoRA (experimental, notebook 04i): training / validation examples never cross the cutoff, gaps
stay NaN. No weights are downloaded here."""

import numpy as np
import pytest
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


# ------------------------------------------------------------------------------------------- served ensemble

def test_blend_averages_quantiles_by_the_weight():
    zs = lambda contexts, steps: np.full((len(contexts), steps, 3), 100.0)          # noqa: E731
    ft = lambda contexts, steps: np.full((len(contexts), steps, 3), 110.0)          # noqa: E731
    out = T.blend(zs, ft, 0.3)([np.ones(5)], 2)
    assert out.shape == (1, 2, 3) and np.allclose(out, 103.0)
    assert T.blend(zs, None, 0.3) is zs and T.blend(zs, ft, 0.0) is zs              # no adapter: plain zero-shot


def test_ensemble_is_its_own_family_and_saves_a_readable_config(tmp_path):
    pytest.importorskip("torch")   # saving/loading the adapter needs torch (the `dl` group; not in CI)
    from pipelines.forecasting import experiment as X

    assert X.family_of(T.ENSEMBLE) == "ensemble" and 0 < T.ENSEMBLE_WEIGHT < 1
    res = T.TuneResult(pipeline=None, cutoff=pd.Timestamp("2026-12-09"), train_examples=10, validation_examples=2,
                       log=[], best_step=0, seconds=1.0, trainable_parameters=5, adapter_state=None)
    cfg = T.save_ensemble(res, tmp_path, "rev1")
    assert cfg["adapter"] is None and cfg["weight_finetuned"] == 0.0 and cfg["zero_shot"] is True   # step 0 won
    import json
    assert json.loads((tmp_path / "foundation_config.json").read_text())["trained_until"] == "2026-12-09"
    import torch
    res.adapter_state, res.best_step = {"x.lora_A.weight": torch.zeros(2, 2)}, 200
    cfg = T.save_ensemble(res, tmp_path, "rev1")
    assert cfg["adapter"] == T.ADAPTER_FILE and cfg["weight_finetuned"] == T.ENSEMBLE_WEIGHT
    assert (tmp_path / T.ADAPTER_FILE).exists()


def test_serving_routes_the_ensemble_through_the_foundation_path(tmp_path, monkeypatch):
    pytest.importorskip("torch")   # saving/loading the adapter needs torch (the `dl` group; not in CI)
    from pipelines.forecasting import registry
    from pipelines.forecasting.inference import load_forecaster
    from pipelines.tests.test_forecasting import synthetic_wide

    d = registry.model_dir(tmp_path, T.ENSEMBLE, "v1")
    res = T.TuneResult(None, pd.Timestamp("2024-12-25"), 1, 1, [], 0, 1.0, 5, None)
    cfg = T.save_ensemble(res, d, "rev1")
    good = {h: {"mase": 0.9, "mae": 1.0} for h in ("1", "2", "4")}
    registry.save_metadata(tmp_path, {"name": T.ENSEMBLE, "version": "v1", "family": "ensemble", "horizons": [1, 2, 4],
                                      "metrics_by_horizon": good, "code_commit": "t", "data_snapshot_sha256": "0" * 64,
                                      "trained_until": "2024-12-25", "features": [], "train_from": T.TRAIN_FROM, "foundation": cfg})
    assert registry.promote(tmp_path, T.ENSEMBLE, "v1", by="test").passed
    fake = lambda contexts, steps: np.stack([np.repeat(c[~np.isnan(c)][-1], steps)[:, None] * [0.9, 1.0, 1.1] for c in contexts])  # noqa: E731
    monkeypatch.setattr(T, "load_ensemble", lambda directory, device=None, batch_size=8: (cfg, fake))
    f = load_forecaster(tmp_path)
    wide = synthetic_wide()
    sid = "tomato|lahore_amis"
    point, interval = f.forecast_with_interval(wide, sid, [1, 4])
    last = wide[sid].dropna().iloc[-1]
    assert point[1] == pytest.approx(last) and interval[4] == (pytest.approx(last * 0.9), pytest.approx(last * 1.1))


def test_final_fit_trains_fixed_steps_and_always_keeps_an_adapter(tmp_path):
    """The served fit must not fall back to step 0 (2026-12-13: best-step picking on 8 weeks kept the untouched
    model, so the 'ensemble' was plain zero-shot). Uses the cached Chronos-3 small weights; skipped without them."""
    pytest.importorskip("peft")
    from huggingface_hub import try_to_load_from_cache

    from pipelines.forecasting.models import foundation as F

    if not isinstance(try_to_load_from_cache(F.MODELS[T.BASE_MODEL]["repo"], "config.json"), str):
        pytest.skip("Chronos-3 small weights not cached")
    res = T.finetune(wide(), wide().index[-1], device="cpu", quick=True, fixed_steps=T.QUICK_FINAL_STEPS)
    assert res.best_step == T.QUICK_FINAL_STEPS and res.adapter_state and res.steps_rule == "fixed 3 steps"
    cfg = T.save_ensemble(res, tmp_path, None)
    assert cfg["adapter"] == T.ADAPTER_FILE and cfg["weight_finetuned"] == T.ENSEMBLE_WEIGHT and not cfg["zero_shot"]
    with pytest.raises(ValueError):
        T.finetune(wide(), wide().index[-1], device="cpu", quick=True, fixed_steps=0)
