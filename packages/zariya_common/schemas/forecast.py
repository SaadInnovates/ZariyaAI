"""Forecast contract between Django and the FastAPI ML service (ARCHITECTURE §5.2). Shared by both sides."""

from __future__ import annotations

from datetime import date, datetime
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field, field_validator

SERVED_HORIZONS = (1, 2, 4, 8, 12)   # mirrors pipelines/forecasting/config.py
ErrorCode = Literal["no_production_model", "series_not_served", "out_of_season", "unknown_series", "bad_horizon", "bad_request", "model_error",
                    "data_unavailable", "unauthorized"]


class ForecastRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")
    commodity: str = Field(min_length=1, max_length=60)
    market: str = Field(min_length=1, max_length=60)
    horizons: list[int] = Field(default_factory=lambda: list(SERVED_HORIZONS), min_length=1)

    @field_validator("horizons")
    @classmethod
    def _served(cls, v: list[int]) -> list[int]:
        bad = sorted(set(v) - set(SERVED_HORIZONS))
        if bad:
            raise ValueError(f"horizons must be among {list(SERVED_HORIZONS)} weeks, got {bad}")
        return sorted(set(v))


class SeriesRef(BaseModel):
    commodity: str
    market: str
    price_type: Literal["wholesale"] = "wholesale"
    unit: Literal["pkr_per_kg"] = "pkr_per_kg"


class ModelRef(BaseModel):
    name: str
    version: str
    family: str
    trained_until: date | None = None
    data_snapshot: str | None = None


class ForecastPointOut(BaseModel):
    horizon: int
    target_week: date          # W-WED week end the forecast is for (weekly mean price)
    yhat: float
    lower: float | None = None
    upper: float | None = None


class ForecastResponse(BaseModel):
    series: SeriesRef
    model: ModelRef
    origin_week: date
    based_on_last_observation_date: date
    generated_at: datetime
    points: list[ForecastPointOut]
    warnings: list[str] = Field(default_factory=list)


class ErrorResponse(BaseModel):
    code: ErrorCode
    detail: str
    last_observation_date: date | None = None


class HealthResponse(BaseModel):
    status: Literal["ok", "degraded"]
    model_loaded: bool
    model: ModelRef | None = None
    database: Literal["ok", "unavailable"]
