"""FastAPI ML service: contract, serving gate, auth and failure modes. Fake repository + a tiny XGBoost model trained
on SYNTHETIC data inside the test (tmp dir) — no database, no real prices, nothing saved in the repo."""

from datetime import date

import numpy as np
import pandas as pd
import pytest

pytest.importorskip("fastapi")
pytest.importorskip("xgboost")

from fastapi.testclient import TestClient  # noqa: E402

from app.main import create_app  # noqa: E402
from app.repositories.history import RepositoryError  # noqa: E402
from app.services.forecast import ForecastService  # noqa: E402
from pipelines.forecasting.inference import load_forecaster  # noqa: E402
from pipelines.tests.test_forecasting_inference import train_xgb_fixture  # noqa: E402
from zariya_common.schemas.forecast import ErrorResponse, ForecastResponse  # noqa: E402

TODAY = date(2026, 12, 3)   # a Thursday: the last complete week ends Wed 2026-12-02
TOKEN = "test-token"


def daily(commodity, market, city, start, end, base, seed):
    days = pd.date_range(start, end, freq="D")
    days = days[days.day_of_week != 6]
    t = np.arange(len(days))
    rng = np.random.default_rng(seed)
    price = base * np.exp(0.0003 * t + 0.15 * np.sin(2 * np.pi * t / 313) + rng.normal(0, 0.02, len(t)))
    return pd.DataFrame({"commodity": commodity, "market": market, "city": city, "price_date": days,
                         "quality_status": "valid", "min_price_std": price - 2, "max_price_std": price + 2,
                         "avg_price_std": np.nan, "fqp_price_std": price})


class FakeRepo:
    def __init__(self, fail=False):
        self.fail, self.calls = fail, 0

    def observations(self, commodities):
        self.calls += 1
        if self.fail:
            raise RepositoryError("database error: OperationalError")
        return pd.concat([daily("tomato", "lahore_amis", "lahore", "2018-06-01", "2026-12-02", 60, 1),
                          daily("wheat", "multan_amis", "multan", "2018-06-01", "2026-08-01", 90, 2)], ignore_index=True)

    def weather(self):
        return pd.DataFrame(columns=["city", "weather_date", "temp_mean_c", "precipitation_mm"])

    def ping(self):
        return not self.fail


@pytest.fixture(scope="module")
def model_dir(tmp_path_factory):
    root = tmp_path_factory.mktemp("models")
    from pipelines.forecasting.data import to_wide, weekly_from_observations

    train_xgb_fixture(root, to_wide(weekly_from_observations(FakeRepo().observations([]))).loc[:"2026-06-30"])
    return root


def client(repo, forecaster, token=TOKEN):
    return TestClient(create_app(repo, forecaster, token, ForecastService(repo, forecaster, today=lambda: TODAY)))


@pytest.fixture
def api(model_dir):
    return client(FakeRepo(), load_forecaster(model_dir))


H = {"X-Internal-Token": TOKEN}


def test_forecast_contract(api):
    r = api.post("/v1/forecast", json={"commodity": "tomato", "market": "lahore_amis"}, headers=H)
    assert r.status_code == 200, r.text
    body = ForecastResponse.model_validate(r.json())
    assert body.origin_week == date(2026, 12, 2) and body.based_on_last_observation_date == date(2026, 12, 2)
    assert [p.horizon for p in body.points] == [1, 2, 4]
    assert [p.target_week for p in body.points] == [date(2026, 12, 9), date(2026, 12, 16), date(2026, 12, 30)]
    assert body.model.family == "xgboost" and body.series.unit == "pkr_per_kg" and body.warnings == []


class RunningWeekRepo(FakeRepo):
    """Also has a price for today (Thursday): it lies in the running week, which the model does not see."""

    def observations(self, commodities):
        return pd.concat([super().observations(commodities),
                          daily("tomato", "lahore_amis", "lahore", "2026-12-03", "2026-12-03", 60, 3)], ignore_index=True)


def test_label_names_the_last_observation_the_model_used(model_dir):
    api = client(RunningWeekRepo(), load_forecaster(model_dir))
    body = ForecastResponse.model_validate(
        api.post("/v1/forecast", json={"commodity": "tomato", "market": "lahore_amis"}, headers=H).json())
    assert body.origin_week == date(2026, 12, 2)
    assert body.based_on_last_observation_date == date(2026, 12, 2)     # not today's (unused) price of 2026-12-03


def test_gate_refusal_has_reason_and_last_date(api):
    r = api.post("/v1/forecast", json={"commodity": "wheat", "market": "multan_amis"}, headers=H)
    assert r.status_code == 409
    e = ErrorResponse.model_validate(r.json())
    assert e.code == "series_not_served" and "since 2026-08-01" in e.detail
    assert e.last_observation_date == date(2026, 8, 1)


def test_series_without_data_and_out_of_scope(api):
    r = api.post("/v1/forecast", json={"commodity": "sugar", "market": "lahore_amis"}, headers=H)
    assert r.status_code == 409 and r.json()["detail"] == "no AMIS data for this market"
    r = api.post("/v1/forecast", json={"commodity": "garlic", "market": "lahore_amis"}, headers=H)
    assert r.status_code == 404 and r.json()["code"] == "unknown_series"


def test_bad_horizon_and_bad_body(api):
    r = api.post("/v1/forecast", json={"commodity": "tomato", "market": "lahore_amis", "horizons": [8]}, headers=H)
    assert r.status_code == 422 and r.json()["code"] == "bad_horizon"
    r = api.post("/v1/forecast", json={"commodity": "tomato"}, headers=H)
    assert r.status_code == 422 and r.json()["code"] == "bad_request"


def test_token_required(api):
    assert api.post("/v1/forecast", json={"commodity": "tomato", "market": "lahore_amis"}).status_code == 401
    r = api.post("/v1/forecast", json={"commodity": "tomato", "market": "lahore_amis"}, headers={"X-Internal-Token": "x"})
    assert r.status_code == 401 and r.json()["code"] == "unauthorized"
    assert api.get("/health").status_code == 200                    # liveness needs no token


def test_no_model_is_a_503_not_a_crash():
    api = client(FakeRepo(), None)
    r = api.post("/v1/forecast", json={"commodity": "tomato", "market": "lahore_amis"}, headers=H)
    assert r.status_code == 503 and r.json()["code"] == "no_production_model"
    h = api.get("/health").json()
    assert h["model_loaded"] is False and h["status"] == "degraded"
    assert api.get("/v1/models", headers=H).json() == {"production": None}


def test_database_down(model_dir):
    api = client(FakeRepo(fail=True), load_forecaster(model_dir))
    r = api.post("/v1/forecast", json={"commodity": "tomato", "market": "lahore_amis"}, headers=H)
    assert r.status_code == 503 and r.json()["code"] == "data_unavailable"
    assert api.get("/health").json()["database"] == "unavailable"


def test_panel_is_cached(model_dir):
    repo = FakeRepo()
    api = client(repo, load_forecaster(model_dir))
    for _ in range(3):
        api.post("/v1/forecast", json={"commodity": "tomato", "market": "lahore_amis", "horizons": [1]}, headers=H)
    assert repo.calls == 1


def test_health_and_models(api):
    h = api.get("/health").json()
    assert h == {"status": "ok", "model_loaded": True, "database": "ok",
                 "model": {"name": "xgboost_global", "version": "v1", "family": "xgboost",
                           "trained_until": "2024-12-25", "data_snapshot": None}}
    assert api.get("/v1/models", headers=H).json()["production"]["version"] == "v1"
