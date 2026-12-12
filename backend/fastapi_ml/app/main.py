"""Zariya FastAPI ML service (internal; only Django calls it).

Run (repo root, PowerShell or CMD):
    uv run --group api uvicorn app.main:create_app_from_env --factory --app-dir backend/fastapi_ml --port 8001

Endpoints: GET /health, GET /v1/models, POST /v1/forecast. Every failure is a typed JSON `ErrorResponse`.
"""

from __future__ import annotations

import logging
import secrets

from fastapi import Depends, FastAPI, Header, Request
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse

from app.repositories.history import HistoryRepository, PostgresRepository
from app.services.forecast import ForecastService
from app.settings import load_settings
from pipelines.forecasting.inference import Forecaster, InferenceError, load_forecaster
from zariya_common.schemas.forecast import ErrorResponse, ForecastRequest, ForecastResponse, HealthResponse

log = logging.getLogger("zariya.ml")

STATUS = {"no_production_model": 503, "series_not_served": 409, "out_of_season": 409, "unknown_series": 404, "bad_horizon": 422,
          "bad_request": 422, "model_error": 500, "data_unavailable": 503, "unauthorized": 401}


def _error(code: str, detail: str, **extra) -> JSONResponse:
    body = ErrorResponse(code=code, detail=detail, **extra)
    return JSONResponse(status_code=STATUS[code], content=body.model_dump(mode="json"))


class Unauthorized(Exception):
    pass


def create_app(repo: HistoryRepository, forecaster: Forecaster | None, token: str = "",
               service: ForecastService | None = None) -> FastAPI:
    svc = service or ForecastService(repo, forecaster)
    app = FastAPI(title="Zariya ML service", version="1.0.0", docs_url="/docs", redoc_url=None)
    app.state.service = svc
    if not token:
        log.warning("FASTAPI_ML_INTERNAL_TOKEN is not set: the ML service accepts unauthenticated requests (dev only)")

    def check_token(x_internal_token: str | None = Header(default=None)):
        if token and not (x_internal_token and secrets.compare_digest(x_internal_token, token)):
            raise Unauthorized()

    @app.exception_handler(Unauthorized)
    async def _unauth(request: Request, exc: Unauthorized):
        return _error("unauthorized", "missing or wrong X-Internal-Token")

    @app.exception_handler(InferenceError)
    async def _inference(request: Request, exc: InferenceError):
        return _error(exc.code, exc.detail, last_observation_date=exc.last_observation_date)

    @app.exception_handler(RequestValidationError)
    async def _invalid(request: Request, exc: RequestValidationError):
        msgs = "; ".join(f"{'.'.join(str(p) for p in e['loc'][1:])}: {e['msg']}" for e in exc.errors())
        code = "bad_horizon" if any("horizons" in e["loc"] for e in exc.errors()) else "bad_request"
        return _error(code, msgs or "invalid request")

    @app.exception_handler(Exception)
    async def _unexpected(request: Request, exc: Exception):
        log.exception("unexpected error")
        return _error("model_error", f"unexpected {exc.__class__.__name__}")

    @app.get("/health", response_model=HealthResponse)
    def health():
        db_ok = svc.repo.ping()
        loaded = svc.forecaster is not None
        return HealthResponse(status="ok" if db_ok and loaded else "degraded", model_loaded=loaded,
                              model=svc.model_ref(), database="ok" if db_ok else "unavailable")

    @app.get("/v1/models", dependencies=[Depends(check_token)])
    def models():
        meta = svc.forecaster.metadata if svc.forecaster else None
        return {"production": meta}

    @app.post("/v1/forecast", response_model=ForecastResponse, dependencies=[Depends(check_token)],
              responses={k: {"model": ErrorResponse} for k in (401, 404, 409, 422, 500, 503)})
    def forecast(req: ForecastRequest):
        return svc.forecast(req)

    return app


def create_app_from_env() -> FastAPI:
    logging.basicConfig(level=logging.INFO)
    s = load_settings()
    try:
        forecaster = load_forecaster(s.model_dir)
    except Exception:  # a broken model file must not stop the service; /health reports model_loaded=false
        log.exception("could not load the production model from %s", s.model_dir)
        forecaster = None
    log.info("production model: %s", forecaster.metadata["name"] + "/" + forecaster.metadata["version"]
             if forecaster else "none (nothing promoted yet)")
    repo = PostgresRepository(s.db)
    return create_app(repo, forecaster, s.internal_token, ForecastService(repo, forecaster, s.cache_seconds))
