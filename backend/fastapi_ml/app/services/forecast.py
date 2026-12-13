"""Forecast one series with the production model, applying the ADR-0012 serving gate first, then the ADR-0015
season rules (only in-season target weeks) and per-series accuracy check (only horizons where the model beat the
naive forecast on that series).

The weekly panel is built with the SAME code the notebooks and the analytics API use
(`pipelines.forecasting.data.weekly_from_observations`) and cached for `cache_seconds`.
"""

from __future__ import annotations

import time
from dataclasses import dataclass, field
from datetime import date, datetime, timezone
from typing import Callable

import pandas as pd

from app.repositories.history import HistoryRepository, RepositoryError
from pipelines.forecasting import config as C
from pipelines.forecasting.data import GateStatus, scope_series, serving_gate, to_wide, weekly_from_observations, weekly_weather
from pipelines.forecasting.inference import Forecaster, InferenceError, complete_weeks
from zariya_common.schemas.forecast import ForecastPointOut, ForecastRequest, ForecastResponse, ModelRef, SeriesRef
from zariya_common.utilities.timeutils import today_pkt


REASONS = {"not_better_than_naive": "the model was not better than last week's price for this series in past weeks",
           "too_few_checks": f"too few past forecasts to check this series (fewer than {C.SERIES_MIN_PAIRS})",
           "not_evaluated": "this series has not been evaluated with the current model yet",
           "not_served_by_model": "the current model does not forecast this many weeks ahead"}


@dataclass
class Panel:
    scope: tuple[str, ...]
    wide: pd.DataFrame
    last_obs: dict[str, date]
    gate: dict[str, GateStatus]
    as_of: date
    loaded_at: float
    last_used: dict[str, date] = field(default_factory=dict)   # last observation inside the complete weeks


class ForecastService:
    def __init__(self, repo: HistoryRepository, forecaster: Forecaster | None, cache_seconds: int = 600,
                 today: Callable[[], date] = today_pkt):
        self.repo, self.forecaster, self.cache_seconds, self.today = repo, forecaster, cache_seconds, today
        self._panel: Panel | None = None
        self._weather: tuple[float, pd.DataFrame] | None = None

    # ------------------------------------------------------------------ metadata
    def model_ref(self) -> ModelRef | None:
        if not self.forecaster:
            return None
        m = self.forecaster.metadata
        return ModelRef(name=m["name"], version=m["version"], family=m["family"],
                        trained_until=m.get("trained_until"), data_snapshot=m.get("data_snapshot_id"))

    # ------------------------------------------------------------------ data
    def panel(self) -> Panel:
        as_of = self.today()
        p = self._panel
        if p and p.as_of == as_of and time.monotonic() - p.loaded_at < self.cache_seconds:
            return p
        try:
            scope = tuple(self.repo.forecast_scope()) if hasattr(self.repo, "forecast_scope") else C.CORE_COMMODITIES
            obs = self.repo.observations(list(scope))
        except RepositoryError as exc:
            raise InferenceError("data_unavailable", str(exc)) from exc
        weekly = weekly_from_observations(obs)
        wide = to_wide(weekly) if len(weekly) else pd.DataFrame()
        last_obs = {C.series_id(c, m): d.date() for (c, m), d in obs.groupby(["commodity", "market"]).price_date.max().items()}
        gate = {g.series: g for g in serving_gate(wide, last_obs, as_of, commodities=scope)}
        # the model only sees complete weeks: the label must name the last observation it actually used
        complete = complete_weeks(wide, as_of).index if len(wide) else pd.DatetimeIndex([])
        used = obs[obs.price_date <= complete[-1]] if len(complete) else obs.iloc[0:0]
        last_used = {C.series_id(c, m): d.date() for (c, m), d in used.groupby(["commodity", "market"]).price_date.max().items()}
        self._panel = Panel(scope, wide, last_obs, gate, as_of, time.monotonic(), last_used)
        return self._panel

    def weekly_weather(self) -> pd.DataFrame:
        w = self._weather
        if w and time.monotonic() - w[0] < self.cache_seconds:
            return w[1]
        try:
            frame = weekly_weather(self.repo.weather())
        except RepositoryError as exc:
            raise InferenceError("data_unavailable", str(exc)) from exc
        self._weather = (time.monotonic(), frame)
        return frame

    # ------------------------------------------------------------------ forecast
    def forecast(self, req: ForecastRequest) -> ForecastResponse:
        if self.forecaster is None:
            raise InferenceError("no_production_model", "no model has passed the promotion gate yet")
        sid = C.series_id(req.commodity, req.market)
        p = self.panel()
        if sid not in scope_series(commodities=p.scope):
            raise InferenceError("unknown_series", f"{sid} is not in the forecasting scope (ADR-0015)")
        if not any(h in self.forecaster.horizons for h in req.horizons):
            raise InferenceError("bad_horizon", f"model {self.forecaster.metadata['name']} serves horizons "
                                 f"{self.forecaster.horizons}, not {sorted(req.horizons)}")
        gate = p.gate[sid]
        if gate.status == "out_of_season":
            raise InferenceError("out_of_season", gate.reason, gate.last_obs_date)
        if not gate.passes:
            raise InferenceError("series_not_served", gate.reason, gate.last_obs_date)
        in_season = [h for h in req.horizons if h in gate.horizons]
        if not in_season:
            raise InferenceError("out_of_season", f"the requested weeks are out of season: AMIS usually publishes it "
                                 f"{gate.season}", gate.last_obs_date)
        horizons, why = self.forecaster.allowed_horizons(sid, in_season)
        # horizons the model was simply not saved for are dropped silently (the page shows "-" for them)
        why = {h: w for h, w in why.items() if w != "not_served_by_model"}
        if not horizons:
            reason = REASONS[next(iter(why.values()))] if why else REASONS["not_evaluated"]
            raise InferenceError("series_not_served", reason, gate.last_obs_date)
        dropped = [f"h{h}_out_of_season" for h in req.horizons
                   if h not in gate.horizons and h in self.forecaster.horizons]
        dropped += [f"h{h}_{w}" for h, w in sorted(why.items())]
        wide = complete_weeks(p.wide, p.as_of)
        wx = self.weekly_weather() if self.forecaster.uses_weather else None
        try:
            yhat, interval = self.forecaster.forecast_with_interval(wide, sid, horizons, wx)
        except InferenceError as exc:
            exc.last_observation_date = exc.last_observation_date or p.last_obs.get(sid)
            raise
        except Exception as exc:  # a model failure must come back as a typed error, never a traceback
            raise InferenceError("model_error", f"{exc.__class__.__name__}: {exc}") from exc
        _, age = self.forecaster.anchor_info(wide, sid)
        origin = wide.index[-1]
        warnings = ([f"last_weekly_price_{age}_weeks_old"] if age > 0 else []) + dropped
        return ForecastResponse(
            series=SeriesRef(commodity=req.commodity, market=req.market),
            model=self.model_ref(),
            origin_week=origin.date(),
            based_on_last_observation_date=p.last_used.get(sid, p.last_obs[sid]),
            generated_at=datetime.now(timezone.utc),
            points=[ForecastPointOut(horizon=h, target_week=(origin + pd.Timedelta(weeks=h)).date(), yhat=round(v, 2),
                                     **_range(interval.get(h), v))
                    for h, v in sorted(yhat.items())],
            warnings=warnings,
        )


def _range(iv: tuple[float, float] | None, yhat: float) -> dict:
    """The 80 % range [q10, q90] around a point forecast, kept consistent (lower <= yhat <= upper, never negative);
    empty for models without quantiles."""
    if iv is None:
        return {}
    lo, hi = iv
    return {"lower": round(max(0.0, min(lo, yhat)), 2), "upper": round(max(hi, yhat), 2)}
