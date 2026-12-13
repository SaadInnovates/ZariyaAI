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


# --------------------------------------------------------------------------------------------- ADR-0015
def seasonal(commodity, weeks, seed):
    """Daily prices that exist only in the given weeks-of-year (a commodity AMIS publishes in season only)."""
    from pipelines.forecasting.season import week_of_year

    d = daily(commodity, "lahore_amis", "lahore", "2014-01-01", "2026-12-02", 40, seed)
    week_end = d.price_date + pd.to_timedelta((2 - d.price_date.dt.day_of_week) % 7, unit="D")
    return d[[week_of_year(t) in weeks for t in week_end]]


class ScopeRepo(FakeRepo):
    """Forecast scope from the catalog view: the core tomato/wheat + carrot (winter) + okra (summer)."""

    def forecast_scope(self):
        return ["carrot", "okra", "tomato", "wheat"]

    def observations(self, commodities):
        assert set(commodities) == {"carrot", "okra", "tomato", "wheat"}
        winter, summer = set(range(1, 18)) | set(range(45, 53)), set(range(18, 41))
        return pd.concat([super().observations(commodities), seasonal("carrot", winter, 7),
                          seasonal("okra", summer, 8)], ignore_index=True)


def test_out_of_season_is_a_typed_answer(model_dir):
    api = client(ScopeRepo(), load_forecaster(model_dir))
    r = api.post("/v1/forecast", json={"commodity": "okra", "market": "lahore_amis"}, headers=H)
    assert r.status_code == 409
    e = ErrorResponse.model_validate(r.json())
    assert e.code == "out_of_season" and e.detail == "out of season: AMIS usually publishes it May–Sep"


def test_new_commodities_need_their_own_accuracy_check(model_dir, tmp_path):
    import json
    import shutil

    # the fixture model has no per-series metrics: like the pre-ADR-0015 model, it serves core commodities only
    api = client(ScopeRepo(), load_forecaster(model_dir))
    r = api.post("/v1/forecast", json={"commodity": "carrot", "market": "lahore_amis"}, headers=H)
    assert r.status_code == 409 and "not been evaluated" in r.json()["detail"]
    assert api.post("/v1/forecast", json={"commodity": "tomato", "market": "lahore_amis"}, headers=H).status_code == 200

    # with per-series metrics: carrot h1/h2 beat naive, h4 did not; tomato is now checked too
    root = tmp_path / "models"
    shutil.copytree(model_dir, root)
    version_dir = next(p.parent for p in root.glob("*/*/metadata.json"))
    (version_dir / "series_metrics.json").write_text(json.dumps({
        "carrot|lahore_amis": {"1": {"mase": 0.9, "n": 60}, "2": {"mase": 0.95, "n": 60}, "4": {"mase": 1.1, "n": 60}},
        "tomato|lahore_amis": {"1": {"mase": 1.3, "n": 60}, "2": {"mase": 1.2, "n": 60}, "4": {"mase": 1.4, "n": 60}},
    }), encoding="utf-8")
    api = client(ScopeRepo(), load_forecaster(root))
    body = ForecastResponse.model_validate(
        api.post("/v1/forecast", json={"commodity": "carrot", "market": "lahore_amis"}, headers=H).json())
    assert [p.horizon for p in body.points] == [1, 2] and "h4_not_better_than_naive" in body.warnings
    r = api.post("/v1/forecast", json={"commodity": "tomato", "market": "lahore_amis"}, headers=H)
    assert r.status_code == 409 and "not better than last week's price" in r.json()["detail"]


def test_range_is_kept_around_the_point_forecast():
    from app.services.forecast import _range

    assert _range(None, 100.0) == {}                                          # point-only model: no range
    assert _range((90.123, 112.456), 100.0) == {"lower": 90.12, "upper": 112.46}
    assert _range((101.0, 99.0), 100.0) == {"lower": 100.0, "upper": 100.0}   # crossing quantiles never exclude yhat
    assert _range((-3.0, 5.0), 2.0)["lower"] == 0.0                           # a price is never negative


def test_observations_are_read_in_small_retried_batches():
    import pandas as pd
    from app.repositories.history import OBS_COLUMNS, PostgresRepository, RepositoryError

    class Flaky(PostgresRepository):
        def __init__(self):
            super().__init__({})
            self.calls, self.failed = [], False

        def _query(self, sql, params, columns):
            self.calls.append(list(params[0]))
            if params[0] == ["e", "f"] and not self.failed:          # one batch drops once (slow link)
                self.failed = True
                raise RepositoryError("database error: OperationalError")
            return pd.DataFrame([{c: (code if c == "commodity" else "2026-12-01" if c == "price_date" else None)
                                  for c in columns} for code in params[0]], columns=OBS_COLUMNS)

    repo = Flaky()
    repo.OBS_BATCH = 2
    repo.RETRY_WAIT_SECONDS = 0
    df = repo.observations(["a", "b", "c", "d", "e", "f"])
    assert repo.calls == [["a", "b"], ["c", "d"], ["e", "f"], ["e", "f"]]
    assert sorted(df.commodity) == ["a", "b", "c", "d", "e", "f"]
