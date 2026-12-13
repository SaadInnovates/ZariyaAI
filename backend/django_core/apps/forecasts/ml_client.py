"""HTTP client for the FastAPI ML service. Typed answers in, typed results out; a down service is an exception the
caller handles (never a crash of the page or the job)."""

from __future__ import annotations

from dataclasses import dataclass

import requests
from django.conf import settings
from pydantic import ValidationError

from zariya_common.schemas.forecast import SERVED_HORIZONS, ErrorResponse, ForecastResponse


class MLServiceUnavailable(Exception):
    """Connection refused, timeout, or an answer that is not the documented contract."""


@dataclass
class ForecastResult:
    ok: ForecastResponse | None = None
    error: ErrorResponse | None = None


class MLClient:
    def __init__(self, base_url: str | None = None, token: str | None = None, timeout: float | None = None,
                 session: requests.Session | None = None):
        self.base_url = (base_url or settings.ML_SERVICE_URL).rstrip("/")
        self.token = settings.ML_INTERNAL_TOKEN if token is None else token
        self.timeout = timeout or settings.ML_TIMEOUT_SECONDS
        self.session = session or requests.Session()

    def _headers(self) -> dict:
        return {"X-Internal-Token": self.token} if self.token else {}

    def forecast(self, commodity: str, market: str, horizons=SERVED_HORIZONS, retries: int = 1) -> ForecastResult:
        body = {"commodity": commodity, "market": market, "horizons": list(horizons)}
        last_exc: Exception | None = None
        for _ in range(retries + 1):
            try:
                r = self.session.post(f"{self.base_url}/v1/forecast", json=body, headers=self._headers(),
                                      timeout=self.timeout)
            except requests.RequestException as exc:
                last_exc = exc
                continue
            try:
                if r.status_code == 200:
                    return ForecastResult(ok=ForecastResponse.model_validate(r.json()))
                return ForecastResult(error=ErrorResponse.model_validate(r.json()))
            except (ValueError, ValidationError) as exc:
                raise MLServiceUnavailable(f"ML service answered HTTP {r.status_code} outside the contract") from exc
        raise MLServiceUnavailable(f"ML service unreachable at {self.base_url}: {last_exc.__class__.__name__}")

    def health(self, timeout: float = 2.0) -> dict | None:
        """The service's /health body, or None when it cannot be reached."""
        try:
            r = self.session.get(f"{self.base_url}/health", timeout=timeout)
            return r.json() if r.status_code == 200 else None
        except (requests.RequestException, ValueError):
            return None
