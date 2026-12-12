"""Chronos-2 + LoRA (notebook 04d): leak-free training data, past-only weather covariates, step alignment, eval mode,
and the registry/serving round trip. Fakes stand in for the pretrained weights - nothing is downloaded or trained."""

import numpy as np
import pandas as pd
import pytest

from pipelines.forecasting import config as C
from pipelines.forecasting import experiment as X
from pipelines.forecasting import registry
from pipelines.forecasting.data import weekly_weather
from pipelines.forecasting.inference import InferenceError, load_forecaster
from pipelines.forecasting.models import finetune as FT
from pipelines.forecasting.splits import walk_forward
from pipelines.tests.test_forecasting import synthetic_weather, synthetic_wide


def fake_predict(items, steps):
    """quantiles = last target value * (1 + 0.01 * step) * (0.95, 1, 1.05)."""
    out = np.empty((len(items), steps, 3))
    for i, it in enumerate(items):
        t = np.asarray(it["target"], dtype=float)
        last = t[~np.isnan(t)][-1]
        for s in range(steps):
            out[i, s] = [last * (1 + 0.01 * (s + 1)) * f for f in (0.95, 1.0, 1.05)]
    return out


def test_variants_and_family():
    assert set(FT.VARIANTS) == {"chronos2_lora", "chronos2_lora_wx", "chronos2_lora_v2"}
    assert all(X.family_of(m) == "foundation_ft" for m in FT.VARIANTS)
    assert X.family_of("chronos2") == "foundation"                 # the zero-shot model is unchanged
    assert FT.weather_features("chronos2_lora") == [] and FT.weather_features("chronos2_lora_wx")[0].startswith("wx_")
    assert FT.PREDICTION_LENGTH == max(C.EVALUATED_HORIZONS) + C.MAX_ANCHOR_AGE_WEEKS
    assert FT.LORA["r"] == 8 and FT.TRAINING["learning_rate"] == 1e-5


def test_training_data_ends_at_the_cutoff():
    wide = synthetic_wide()
    cutoff = walk_forward(wide.index)[0].start                    # first walk-forward origin
    inputs, used = FT.training_inputs(wide, cutoff)
    assert used == list(wide.columns)
    for sid, item in zip(used, inputs):
        s = wide[sid].loc[:cutoff]
        assert len(item["target"]) == len(s.loc[s.first_valid_index():])   # nothing after the cutoff
        assert item["target"][-1] == pytest.approx(s.iloc[-1])
        assert "past_covariates" not in item
    assert np.isnan(inputs[0]["target"]).any()                    # gaps stay missing, not filled


def test_short_series_are_left_out():
    wide = synthetic_wide()
    cutoff = wide.index[FT.MIN_TRAIN_WEEKS - 2]
    inputs, used = FT.training_inputs(wide, cutoff)
    assert inputs == [] and used == []


def test_weather_covariates_are_past_only_and_aligned():
    wide = synthetic_wide()
    ww = weekly_weather(synthetic_weather())
    cutoff = walk_forward(wide.index)[0].start
    inputs, used = FT.training_inputs(wide, cutoff, weather=True, wweather=ww)
    item, sid = inputs[1], used[1]
    s = wide[sid].loc[:cutoff]
    dates = s.loc[s.first_valid_index():].index
    city = FT.city_of(sid)
    for v in FT.WEATHER_VARS:
        assert len(item["past_covariates"][v]) == len(item["target"])
        np.testing.assert_allclose(item["past_covariates"][v], ww[(city, v)].reindex(dates).to_numpy(), rtol=1e-6)
    assert "future_covariates" not in item                       # future weather is never known
    with pytest.raises(ValueError):
        FT.training_inputs(wide, cutoff, weather=True, wweather=None)


def test_lagged_origin_uses_the_right_step_and_covariate_dates():
    idx = pd.date_range("2024-01-03", periods=60, freq="W-WED")
    wide = pd.DataFrame({"tomato|lahore_amis": np.linspace(50, 80, 60)}, index=idx)
    wide.iloc[-2:, 0] = np.nan                                    # last price 2 weeks before the origin
    ww = pd.DataFrame({("lahore", "temp_mean_c"): np.arange(60.0), ("lahore", "precip_mm"): np.zeros(60)}, index=idx)
    seen = []

    def spy(items, steps):
        seen.extend(items)
        return fake_predict(items, steps)

    out = FT.forecast_origin(spy, wide, idx[-1], (1, 4), weather=True, wweather=ww).set_index("horizon").q50
    last = wide.iloc[-3, 0]
    assert out[1] == pytest.approx(last * 1.03) and out[4] == pytest.approx(last * 1.06)
    temp = seen[0]["past_covariates"]["temp_mean_c"]
    assert len(temp) == len(seen[0]["target"]) and temp[-1] == 57.0    # weather of the last observed week, not later


def test_walk_forward_covers_every_origin_without_lookahead():
    wide = synthetic_wide()
    folds = walk_forward(wide.index)[-3:]
    seen = []

    def spy(items, steps):
        seen.append(items)
        return fake_predict(items, steps)

    long = FT.walk_forward_finetuned(spy, wide, folds, weather=False)
    origins = [o for f in folds for o in f.test_origins]
    assert len(seen) == len(origins)                              # one call per origin
    assert set(long.origin) == set(origins) and not long.duplicated(["series", "origin", "horizon"]).any()
    for origin, items in zip(origins, seen):
        assert all(len(it["target"]) <= wide.index.get_loc(origin) + 1 for it in items)


def test_lora_needs_peft(monkeypatch):
    monkeypatch.setattr(FT.importlib.util, "find_spec", lambda name: None)
    with pytest.raises(RuntimeError, match="peft"):
        FT.require_peft()


def test_predict_runs_in_eval_mode_without_cross_learning():
    torch = pytest.importorskip("torch")
    seen = {}

    class Model:
        training = True

        def eval(self):
            self.training = False

    class FakePipe:
        model = Model()

        def predict_quantiles(self, inputs, prediction_length, quantile_levels, **kw):
            seen.update(kw, inputs=inputs)
            return [torch.ones(1, prediction_length, len(quantile_levels)) for _ in inputs], None

    pipe = FakePipe()
    out = FT.make_predict(pipe)([{"target": np.ones(10, dtype="float32"),
                                  "past_covariates": {"temp_mean_c": np.zeros(10, dtype="float32")}}], 3)
    assert out.shape == (1, 3, 3) and pipe.model.training is False and seen["cross_learning"] is False
    assert isinstance(seen["inputs"][0]["target"], torch.Tensor)


def test_final_fit_and_serving_round_trip(tmp_path, monkeypatch):
    wide = synthetic_wide()
    ww = weekly_weather(synthetic_weather())
    calls = {}

    def fake_finetune(model, wide_, cutoff, wweather=None, **kw):
        calls.update(model=model, cutoff=cutoff, quick=kw.get("quick"))
        return FT.FineTuneResult(None, list(wide_.columns), cutoff, FT.QUICK_TRAINING, [], None, 10, 100, 1.0)

    def fake_save(result, directory, model, revision):
        directory.mkdir(parents=True, exist_ok=True)
        cfg = {"model": model, "weather": FT.VARIANTS[model]["weather"], "context_weeks": 512, "revision": revision}
        (directory / "foundation_config.json").write_text(__import__("json").dumps(cfg), encoding="utf-8")
        return cfg

    monkeypatch.setattr(FT, "finetune", fake_finetune)
    monkeypatch.setattr(FT, "save", fake_save)
    monkeypatch.setattr(FT.F, "resolve_revision", lambda repo: "rev1")
    monkeypatch.setattr(FT, "load", lambda d, device=None, batch_size=8: (
        __import__("json").loads((d / "foundation_config.json").read_text(encoding="utf-8")), fake_predict))

    d = registry.model_dir(tmp_path, "chronos2_lora_wx", "v1")
    extra = X.fit_final("chronos2_lora_wx", wide, ww, d, quick=True)
    assert calls == {"model": "chronos2_lora_wx", "cutoff": wide.index[-1], "quick": True}
    assert extra["features"] == FT.weather_features("chronos2_lora_wx") and not (d / "_trainer").exists()
    good = {h: {"mase": 0.9, "mae": 1.0} for h in ("1", "2", "4")}
    registry.save_metadata(tmp_path, {"name": "chronos2_lora_wx", "version": "v1", "family": "foundation_ft",
                                      "horizons": [1, 2, 4], "metrics_by_horizon": good, "code_commit": "test",
                                      "data_snapshot_sha256": "0" * 64, "trained_until": "2024-12-25", **extra})
    assert registry.promote(tmp_path, "chronos2_lora_wx", "v1", by="test").passed
    f = load_forecaster(tmp_path)
    assert f.uses_weather                                         # the ML service will pass weekly weather
    sid = "tomato|lahore_amis"
    with pytest.raises(InferenceError) as e:
        f.forecast(wide, sid, [1])
    assert e.value.code == "data_unavailable"
    out = f.forecast(wide, sid, [1, 2, 4], ww)
    last = wide[sid].dropna().iloc[-1]
    assert out[1] == pytest.approx(last * 1.01) and out[4] == pytest.approx(last * 1.04)


def test_yearly_adapters_never_score_what_they_trained_on():
    idx = pd.date_range("2021-01-06", "2026-12-09", freq="W-WED")
    folds = walk_forward(idx)
    cuts = FT.yearly_cutoffs(folds)
    assert [c.year for c in cuts] == sorted({f.start.year for f in folds})
    covered = []
    for k, cut in enumerate(cuts):
        mine = FT.folds_of(folds, cuts, k)
        assert mine and all(f.start >= cut for f in mine)
        covered += mine
    assert sorted(f.number for f in covered) == sorted(f.number for f in folds)       # every fold exactly once


def test_v2_variant_settings():
    assert FT.prediction_length("chronos2_lora_v2") == 8 and FT.prediction_length("chronos2_lora") == FT.PREDICTION_LENGTH
    assert FT.training_settings("chronos2_lora_v2")["num_steps"] == 800
    assert FT.training_settings("chronos2_lora_v2", quick=True)["num_steps"] == FT.QUICK_TRAINING["num_steps"]
    assert X.family_of("chronos2_lora_v2") == "foundation_ft"


def test_training_inputs_start_from_train_from():
    idx = pd.date_range("2010-01-06", periods=800, freq="W-WED")
    wide = pd.DataFrame({"tomato|lahore_amis": np.linspace(10, 90, 800)}, index=idx)
    inputs, used = FT.training_inputs(wide, idx[-1], train_from="2015-01-01")
    assert used == ["tomato|lahore_amis"] and len(inputs[0]["target"]) == int((idx >= "2015-01-01").sum())
