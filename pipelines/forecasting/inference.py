"""Serve the production model: load it from the file registry and forecast ONE series from its weekly history.

Model files per family (written by the Colab notebook 05 with the `save` helpers of each model module):
    xgboost      xgb_h{h}.json per served horizon; metadata["features"] lists the input columns
    arima        arima_spec.json (order, Fourier terms, estimated parameters per series)
    gru | lstm   state_dict.pt + rnn_config.json (torch is imported only for these families)
    foundation   foundation_config.json (pretrained Chronos / TimesFM checkpoint + pinned revision, zero-shot;
                 the weights are downloaded from Hugging Face on first load and cached)
    ensemble       foundation_config.json [+ lora_adapter.pt] (zero-shot Chronos-3 small blended with its LoRA-tuned copy,
                   weight in the config; ADR-0014 note 2026-12-13)
    foundation_ft  foundation_config.json + lora_adapter/ (Chronos-2 fine-tuned with LoRA; the adapter is applied to
                 the pinned base checkpoint; weather variants list `wx_` features so the service passes weather)

The forecast origin is the last row of the `wide` frame the caller passes (the service cuts it at the last COMPLETE
week). Every model works on log(y / anchor), where anchor = last observed weekly value (age <= 4 weeks).
"""

from __future__ import annotations

import json
from dataclasses import dataclass
from pathlib import Path
from typing import Any

import numpy as np
import pandas as pd

from pipelines.forecasting import config as C
from pipelines.forecasting import registry
from pipelines.forecasting.data import anchor as anchor_of


class InferenceError(Exception):
    def __init__(self, code: str, detail: str, last_observation_date=None):
        super().__init__(detail)
        self.code, self.detail, self.last_observation_date = code, detail, last_observation_date


@dataclass
class Forecaster:
    metadata: dict[str, Any]
    impl: Any
    # ADR-0015: walk-forward accuracy of this model per series, {series: {"1": {"mase": .., "n": ..}, ...}}, from
    # `series_metrics.json` next to the model. None for models saved before ADR-0015.
    series_metrics: dict[str, dict[str, dict[str, float]]] | None = None

    def allowed_horizons(self, series: str, horizons: list[int]) -> tuple[list[int], dict[int, str]]:
        """Horizons this model may serve for `series` (ADR-0015 per-series check) and why the others may not.
        A horizon is served only if the model's MASE on this series and horizon is < 1 over >= SERIES_MIN_PAIRS
        scored forecasts. Models without per-series metrics serve the core commodities only (as before ADR-0015)."""
        commodity, _ = C.split_series_id(series)
        # a horizon the model was not saved for (e.g. 8 / 12 weeks for a model from before 2026-12-13) is skipped,
        # not an error: the other horizons are still served
        why: dict[int, str] = {h: "not_served_by_model" for h in horizons if h not in self.horizons}
        horizons = [h for h in horizons if h in self.horizons]
        if self.series_metrics is None:
            if commodity in C.CORE_COMMODITIES:
                return list(horizons), why
            return [], {**why, **{h: "not_evaluated" for h in horizons}}
        per_h = self.series_metrics.get(series) or {}
        ok = []
        for h in horizons:
            m = per_h.get(str(h)) or per_h.get(h)
            if not m or m.get("n", 0) < C.SERIES_MIN_PAIRS or m.get("mase") is None or np.isnan(m["mase"]):
                why[h] = "too_few_checks" if m else "not_evaluated"
            elif m["mase"] >= 1:
                why[h] = "not_better_than_naive"
            else:
                ok.append(h)
        return ok, why

    @property
    def horizons(self) -> list[int]:
        return [int(h) for h in self.metadata["horizons"]]

    @property
    def uses_weather(self) -> bool:
        return any(f.startswith("wx_") for f in self.metadata.get("features", []))

    def anchor_info(self, wide: pd.DataFrame, series: str) -> tuple[float, int]:
        value, age = anchor_of(wide[[series]])
        a, g = value[series].iloc[-1], age[series].iloc[-1]
        if np.isnan(a) or np.isnan(g) or g > C.MAX_ANCHOR_AGE_WEEKS:
            raise InferenceError("series_not_served", f"no observed weekly price in the last {C.MAX_ANCHOR_AGE_WEEKS + 1} weeks")
        return float(a), int(g)

    def forecast(self, wide: pd.DataFrame, series: str, horizons: list[int],
                 wweather: pd.DataFrame | None = None) -> dict[int, float]:
        return self.forecast_with_interval(wide, series, horizons, wweather)[0]

    def forecast_with_interval(self, wide: pd.DataFrame, series: str, horizons: list[int],
                               wweather: pd.DataFrame | None = None
                               ) -> tuple[dict[int, float], dict[int, tuple[float, float]]]:
        """Point forecasts and, for models that predict quantiles (Chronos / TimesFM / TiRex, LoRA), the 80 % range
        [q10, q90] per horizon. Point-only models (XGBoost, ARIMA, GRU/LSTM) return an empty range dict."""
        bad = sorted(set(horizons) - set(self.horizons))
        if bad:
            raise InferenceError("bad_horizon", f"model {self.metadata['name']} serves horizons {self.horizons}, not {bad}")
        if series not in wide:
            raise InferenceError("unknown_series", f"no weekly history for {series}")
        self.anchor_info(wide, series)
        family = self.metadata["family"]
        if family == "xgboost":
            return self._xgb(wide, series, horizons, wweather), {}
        if family == "arima":
            from pipelines.forecasting.models.arima import forecast_series

            out = forecast_series(wide[series], self.impl, series, horizons)
            if out is None:
                raise InferenceError("series_not_served", f"the ARIMA model has no parameters for {series}")
            return out, {}
        if family in ("foundation", "ensemble"):
            return self._foundation(wide, series, horizons)
        if family == "foundation_ft":
            return self._finetuned(wide, series, horizons, wweather)
        return self._rnn(wide, series, horizons), {}

    def _finetuned(self, wide, series, horizons, wweather):
        from pipelines.forecasting.models.finetune import forecast_origin

        cfg, predict = self.impl
        if cfg["weather"] and wweather is None:
            raise InferenceError("data_unavailable", "this model needs weather data, none was given")
        out = forecast_origin(predict, wide[[series]], wide.index[-1], list(horizons), cfg["weather"], wweather,
                              cfg["context_weeks"])
        if out.empty:
            raise InferenceError("series_not_served", f"no observed weekly price in the last {C.MAX_ANCHOR_AGE_WEEKS + 1} weeks")
        return ({int(r.horizon): float(r.q50) for r in out.itertuples()},
                {int(r.horizon): (float(r.q10), float(r.q90)) for r in out.itertuples()})

    def _foundation(self, wide, series, horizons):
        from pipelines.forecasting.models.foundation import context_at

        cfg, predictor = self.impl
        got = context_at(wide[series], wide.index[-1], cfg["context_weeks"])
        if got is None:
            raise InferenceError("series_not_served", f"no observed weekly price in the last {C.MAX_ANCHOR_AGE_WEEKS + 1} weeks")
        context, lag = got
        q = predictor([context], lag + max(horizons))[0]
        qs = cfg["quantiles"]
        median, lo, hi = qs.index(0.5), qs.index(0.1), qs.index(0.9)
        return ({h: float(q[lag + h - 1, median]) for h in horizons},
                {h: (float(q[lag + h - 1, lo]), float(q[lag + h - 1, hi])) for h in horizons})

    def _xgb(self, wide, series, horizons, wweather):
        from pipelines.forecasting.features import build_frame

        if self.uses_weather and wweather is None:
            raise InferenceError("data_unavailable", "this model needs weather data, none was given")
        frame = build_frame(wide[[series]], horizons=tuple(horizons), wweather=wweather if self.uses_weather else None,
                            climatology_until=self.metadata.get("climatology_until", C.FIRST_ORIGIN))
        last = frame[frame.origin == wide.index[-1]].set_index("horizon")
        out = {}
        for h in horizons:
            row = last.loc[[h], self.metadata["features"]]
            out[h] = float(last.loc[h, "anchor"] * np.exp(self.impl[h].predict(row)[0]))
        return out

    def _rnn(self, wide, series, horizons):
        from pipelines.forecasting.models.rnn import build_sequences, predict_last

        model, cfg = self.impl
        seq = build_sequences(wide[[series]], horizons=tuple(cfg["horizons"]), window=cfg["window"])
        rows = np.flatnonzero(pd.DatetimeIndex(seq.keys.origin) == wide.index[-1])
        if len(rows) == 0:
            raise InferenceError("series_not_served", f"fewer than {cfg['window']} weeks of history for {series}")
        p = predict_last(model, seq, rows[-1:])[0]
        a = float(seq.keys.anchor.iloc[rows[-1]])
        return {h: a * float(np.exp(p[cfg["horizons"].index(h)])) for h in horizons}


def load_forecaster(root: Path) -> Forecaster | None:
    """The production model named by `<root>/production.json`, or None when nothing has been promoted yet."""
    pointer = registry.production_pointer(root)
    if not pointer:
        return None
    meta = registry.load_metadata(root, pointer["name"], pointer["version"])
    d = registry.model_dir(root, pointer["name"], pointer["version"])
    family = meta["family"]
    if family == "xgboost":
        from pipelines.forecasting.models import xgb

        impl = xgb.load(d, [int(h) for h in meta["horizons"]], meta["features"])
    elif family == "arima":
        impl = json.loads((d / "arima_spec.json").read_text(encoding="utf-8"))
    elif family == "foundation":
        from pipelines.forecasting.models import foundation
        cfg = foundation.load_config(d)
        impl = (cfg, foundation.load_predictor(cfg["model"], cfg.get("revision"), batch_size=8))
    elif family == "foundation_ft":
        from pipelines.forecasting.models import finetune
        impl = finetune.load(d, batch_size=8)
    elif family == "ensemble":
        from pipelines.forecasting.models import chronos3_ft
        impl = chronos3_ft.load_ensemble(d, batch_size=8)
    elif family in ("gru", "lstm"):
        from pipelines.forecasting.models import rnn

        impl = rnn.load(d)
    else:
        raise InferenceError("model_error", f"unknown model family {family!r}")
    sm = d / "series_metrics.json"
    series_metrics = json.loads(sm.read_text(encoding="utf-8")) if sm.exists() else None
    return Forecaster(meta, impl, series_metrics)


def complete_weeks(wide: pd.DataFrame, as_of) -> pd.DataFrame:
    """Cut the weekly panel at the last week (W-WED) that has fully ended on `as_of`; a running week is partial."""
    return wide.loc[:pd.Timestamp(as_of)]
