"""Forecast store + Sprint 5 endpoints: regeneration with a mocked ML service (ok / gate refusal / model error /
service down / no model), stored-forecast reads, registry sync (rule 8), health, runs, weather, dashboard, and
anonymous users cannot mutate anything (APP-07). SYNTHETIC data only."""

from datetime import date, datetime, timezone
from decimal import Decimal

import numpy as np
import pandas as pd
import pytest
from django.core.cache import cache
from django.core.management import call_command
from rest_framework.test import APIClient

from apps.catalog.models import City
from apps.forecasts import services as F
from apps.forecasts.ml_client import ForecastResult, MLServiceUnavailable
from apps.forecasts.models import ForecastRun, ModelVersion, SeriesForecastStatus
from apps.ingestion.models import IngestionRun
from apps.sources.models import DataSource, RawFetch
from apps.weather.models import WeatherDaily
from pipelines.forecasting import registry
from tests.test_analytics_api import data  # noqa: F401  (synthetic tomato @ Lahore/Multan + onion @ Lahore)
from zariya_common.schemas.forecast import ErrorResponse, ForecastResponse


@pytest.fixture
def client():
    cache.clear()
    return APIClient()


def ok_response(commodity, market, based_on=date(2026, 11, 30), origin=date(2026, 11, 25)):
    return ForecastResponse.model_validate({
        "series": {"commodity": commodity, "market": market},
        "model": {"name": "xgb_global", "version": "v1", "family": "xgboost", "trained_until": "2026-11-18"},
        "origin_week": origin.isoformat(), "based_on_last_observation_date": based_on.isoformat(),
        "generated_at": "2026-12-01T15:00:00Z",
        "points": [{"horizon": h, "target_week": (pd.Timestamp(origin) + pd.Timedelta(weeks=h)).date().isoformat(),
                    "yhat": 100.0 + h} for h in (1, 2, 4)],
        "warnings": []})


class FakeML:
    """tomato@lahore served; tomato@multan model error; carrot out of season; everything else refused by the gate."""

    def __init__(self, down=False, no_model=False, based_on=date(2026, 11, 30)):
        self.down, self.no_model, self.based_on, self.calls = down, no_model, based_on, 0

    def forecast(self, commodity, market, horizons=(1, 2, 4)):
        self.calls += 1
        if self.down:
            raise MLServiceUnavailable("ML service unreachable at http://x: ConnectionError")
        if self.no_model:
            return ForecastResult(error=ErrorResponse(code="no_production_model", detail="no model"))
        if (commodity, market) == ("tomato", "lahore_amis"):
            return ForecastResult(ok=ok_response(commodity, market, self.based_on))
        if (commodity, market) == ("tomato", "multan_amis"):
            return ForecastResult(error=ErrorResponse(code="model_error", detail="ValueError: boom"))
        if commodity == "carrot":
            return ForecastResult(error=ErrorResponse(code="out_of_season", detail="out of season: AMIS usually "
                                                      "publishes it Nov–Apr", last_observation_date=date(2026, 5, 6)))
        return ForecastResult(error=ErrorResponse(code="series_not_served", detail="no AMIS data for this market"))

    def health(self, timeout=2.0):
        return None if self.down else {"status": "ok", "model_loaded": True, "database": "ok",
                                       "model": {"name": "xgb_global", "version": "v1", "family": "xgboost"}}


# ------------------------------------------------------------------------------------------- regeneration
def test_before_any_run_the_page_says_so(client, data):  # noqa: F811
    r = client.get("/api/v1/forecasts/", {"commodity": "tomato", "market": "lahore_amis"})
    assert r.status_code == 200
    body = r.json()
    assert body["status"] == "no_forecast" and body["forecast"] is None
    assert body["reason"] == "no forecast has been generated yet" and body["last_observation_date"] == "2026-11-30"


def test_regenerate_stores_served_unavailable_and_failed(client, data, monkeypatch):  # noqa: F811
    monkeypatch.setattr(F, "today_pkt", lambda: date(2026, 12, 1))       # week ending 12-02 still running
    run = F.regenerate_forecasts(FakeML())
    n = len(F.scope_ids())
    assert n == 41 * 3                    # the catalog seed enables the 41 commodities with AMIS prices (ADR-0015)
    assert run.status == "partial" and (run.n_served, run.n_failed, run.n_unavailable) == (1, 1, n - 2)
    assert "tomato|multan_amis: model_error" in run.error_summary

    body = client.get("/api/v1/forecasts/", {"commodity": "tomato", "market": "lahore_amis"}).json()
    assert body["status"] == "served" and body["unit"] == "pkr_per_kg"
    fc = body["forecast"]
    assert [p["horizon"] for p in fc["points"]] == [1, 2, 4] and fc["points"][0]["yhat"] == 101.0
    assert fc["points"][0]["target_week"] == "2026-12-02" and fc["based_on_last_observation_date"] == "2026-11-30"
    assert fc["model"]["name"] == "xgb_global" and fc["warnings"] == []

    sugar = client.get("/api/v1/forecasts/", {"commodity": "sugar", "market": "lahore_amis"}).json()
    assert sugar["status"] == "unavailable" and sugar["reason"] == "no AMIS data for this market" and sugar["forecast"] is None

    multan = client.get("/api/v1/forecasts/", {"commodity": "tomato", "market": "multan_amis"}).json()
    assert multan["status"] == "failed" and multan["forecast"] is None       # never had a good forecast

    ov = client.get("/api/v1/forecasts/overview/").json()
    assert len(ov["series"]) == n and ov["last_run"]["status"] == "partial"
    assert [s["commodity"] for s in ov["series"][:3]] == ["onion"] * 3        # core commodities first (ADR-0012 order)


def test_out_of_season_and_scope_from_the_catalog(client, data):  # noqa: F811
    from apps.catalog.models import Commodity

    F.regenerate_forecasts(FakeML())
    carrot = client.get("/api/v1/forecasts/", {"commodity": "carrot", "market": "lahore_amis"}).json()
    assert carrot["status"] == "out_of_season" and carrot["forecast"] is None
    assert "Nov–Apr" in carrot["reason"] and carrot["last_observation_date"] == "2026-05-06"
    row = next(s for s in client.get("/api/v1/forecasts/overview/").json()["series"]
               if (s["commodity"], s["market"]) == ("carrot", "lahore_amis"))
    assert row["status"] == "out_of_season" and row["name_en"] == "Carrot" and row["group"] == "perishable"
    assert row["category"] == "vegetable"

    Commodity.objects.filter(code="carrot").update(forecast_enabled=False)     # an admin takes it out of scope
    cache.clear()
    assert client.get("/api/v1/forecasts/", {"commodity": "carrot", "market": "lahore_amis"}).status_code == 404
    assert all(s["commodity"] != "carrot" for s in client.get("/api/v1/forecasts/overview/").json()["series"])
    com = {c["code"]: c for c in client.get("/api/v1/commodities/").json()}
    assert com["carrot"]["forecast_enabled"] is False and com["tomato"]["forecast_enabled"] is True
    assert com["masoor_whole_imported"]["group"] == "staple"


def test_stale_forecast_is_flagged(client, data, monkeypatch):  # noqa: F811
    F.regenerate_forecasts(FakeML())                                      # origin week 11-25; a price on 11-30 exists
    get = lambda: client.get("/api/v1/forecasts/", {"commodity": "tomato", "market": "lahore_amis"}).json()["forecast"]
    monkeypatch.setattr(F, "today_pkt", lambda: date(2026, 12, 1))       # 11-30 is in the running week: not stale
    assert "stale_forecast" not in get()["warnings"]
    monkeypatch.setattr(F, "today_pkt", lambda: date(2026, 12, 3))       # week ending 12-02 complete: newer data
    assert "stale_forecast" in get()["warnings"]


def test_actuals_hold_complete_weeks_only(client, data, monkeypatch):  # noqa: F811
    get = lambda: client.get("/api/v1/forecasts/", {"commodity": "tomato", "market": "lahore_amis"}).json()["actual"]
    monkeypatch.setattr(F, "today_pkt", lambda: date(2026, 12, 1))       # 11-30 lies in the running week (ends 12-02)
    weeks = [a["week_end"] for a in get()]
    assert weeks and weeks[-1] == "2026-11-25" and "2026-12-02" not in weeks
    monkeypatch.setattr(F, "today_pkt", lambda: date(2026, 12, 2))       # Wednesday: that week is complete now
    assert get()[-1]["week_end"] == "2026-12-02"


def test_ml_down_keeps_the_last_good_forecast(client, data):  # noqa: F811
    F.regenerate_forecasts(FakeML())
    ml = FakeML(down=True)
    run = F.regenerate_forecasts(ml)
    assert run.status == "failed" and "unreachable" in run.error_summary and ml.calls == 1   # stops at the first failure
    body = client.get("/api/v1/forecasts/", {"commodity": "tomato", "market": "lahore_amis"}).json()
    assert body["status"] == "served" and body["forecast"]["points"]


def test_no_production_model(client, data):  # noqa: F811
    run = F.regenerate_forecasts(FakeML(no_model=True))
    assert run.status == "failed" and run.error_summary.startswith("no production model")
    body = client.get("/api/v1/forecasts/", {"commodity": "tomato", "market": "lahore_amis"}).json()
    assert body["status"] == "no_forecast" and "no production model" in body["reason"]


def test_command_records_a_failed_run_instead_of_crashing(data, settings, capsys):  # noqa: F811
    settings.ML_SERVICE_URL = "http://127.0.0.1:9"          # nothing listens on the discard port
    settings.ML_TIMEOUT_SECONDS = 0.5
    call_command("regenerate_forecasts")
    assert "status=failed" in capsys.readouterr().out
    assert ForecastRun.objects.get().status == "failed"


def test_out_of_scope_series_is_404(client, data):  # noqa: F811
    r = client.get("/api/v1/forecasts/", {"commodity": "garlic", "market": "lahore_amis"})
    assert r.status_code == 404 and "forecasting scope" in r.json()["detail"]


# ------------------------------------------------------------------------------------------- registry (rule 8)
def _meta(version, mase=0.9):
    m = {str(h): {"mase": mase, "mae": 5.0} for h in (1, 2, 4)}
    return {"name": "xgb_global", "version": version, "family": "xgboost", "horizons": [1, 2, 4], "features": [],
            "data_snapshot_sha256": "0" * 64, "data_snapshot_id": "2026-12-03_abcd1234", "train_from": "2019-01-02",
            "trained_until": "2026-11-18", "metrics_by_horizon": m, "code_commit": "abc"}


@pytest.mark.django_db
def test_sync_follows_the_pointer_only(tmp_path, client):
    registry.save_metadata(tmp_path, _meta("v1"))
    registry.save_metadata(tmp_path, _meta("v2", mase=1.2))                 # fails the gate
    out = F.sync_model_registry(tmp_path)
    assert out["production"] is None and set(ModelVersion.objects.values_list("stage", flat=True)) == {"candidate"}
    assert registry.promote(tmp_path, "xgb_global", "v1", by="test").passed
    F.sync_model_registry(tmp_path)
    assert ModelVersion.objects.get(version="v1").stage == "production"
    assert not registry.promote(tmp_path, "xgb_global", "v2", by="test").passed
    F.sync_model_registry(tmp_path)
    assert ModelVersion.objects.get(version="v2").stage == "candidate"      # never silently promoted
    models = client.get("/api/v1/models/").json()["models"]
    assert models[0]["version"] == "v1" and models[0]["stage"] == "production"
    registry.promote(tmp_path, "xgb_global", "v2", by="test", force_reason="owner override for the test")
    F.sync_model_registry(tmp_path)
    assert dict(ModelVersion.objects.values_list("version", "stage")) == {"v1": "archived", "v2": "production"}


# ------------------------------------------------------------------------------------------- ops endpoints
def test_health_reports_ml_down_without_failing(client, data, monkeypatch):  # noqa: F811
    from apps.analytics import ops

    monkeypatch.setattr(ops, "MLClient", lambda: FakeML(down=True))
    body = client.get("/api/v1/health/").json()
    assert body["database"] == "ok" and body["ml_service"]["status"] == "unavailable" and body["status"] == "degraded"
    monkeypatch.setattr(ops, "MLClient", lambda: FakeML())
    assert client.get("/api/v1/health/").json()["ml_service"]["model_loaded"] is True


def test_ingestion_runs(client, data):  # noqa: F811
    src = DataSource.objects.get(code="amis")
    for i in range(3):
        IngestionRun.objects.create(job_name="ingest_amis", source=src, mode="incremental", status="success", rows_fetched=i)
    IngestionRun.objects.create(job_name="ingest_pbs", source=DataSource.objects.get(code="pbs"), mode="incremental",
                                status="failed", error_summary="HTTP 503")
    runs = client.get("/api/v1/ingestion/runs/", {"limit": 2}).json()["runs"]
    assert len(runs) == 2 and runs[0]["job_name"] == "ingest_pbs" and runs[0]["error_summary"] == "HTTP 503"
    only = client.get("/api/v1/ingestion/runs/", {"job": "ingest_amis"}).json()["runs"]
    assert {r["job_name"] for r in only} == {"ingest_amis"} and len(only) == 3
    assert client.get("/api/v1/ingestion/runs/", {"limit": 0}).status_code == 400


def test_weather_summary(client, data):  # noqa: F811
    src = DataSource.objects.get(code="open_meteo")
    city = City.objects.get(code="lahore")
    rf = RawFetch.objects.create(source=src, sha256="b" * 64, file_path="raw/w", request_url="http://example.org",
                                 fetched_at=datetime(2026, 12, 1, tzinfo=timezone.utc), adapter_version="t", status="parsed")
    days = pd.date_range("2022-01-01", "2026-11-30", freq="D")
    doy = days.day_of_year.to_numpy()
    WeatherDaily.objects.bulk_create([WeatherDaily(
        source=src, city=city, weather_date=d.date(), temp_max_c=Decimal(str(round(t + 6, 1))),
        temp_min_c=Decimal(str(round(t - 6, 1))), temp_mean_c=Decimal(str(round(t, 1))),
        precipitation_mm=Decimal("2.0") if k % 7 == 0 else Decimal("0.0"), raw_fetch=rf, fetched_at=rf.fetched_at)
        for k, (d, t) in enumerate(zip(days, 25 + 10 * np.sin(2 * np.pi * doy / 365)))])
    body = client.get("/api/v1/weather/summary/", {"city": "lahore"}).json()
    assert body["credit"] == "Weather data by Open-Meteo.com (CC BY 4.0)" and body["latest_date"] == "2026-11-30"
    assert len(body["weekly"]) == 12 and all(w["temp_normal_c"] is not None for w in body["weekly"])
    assert abs(body["weekly"][-1]["temp_anomaly_c"]) < 1.5                  # same seasonal curve every year
    empty = client.get("/api/v1/weather/summary/", {"city": "multan"}).json()
    assert empty["daily"] == [] and empty["latest_date"] is None
    assert client.get("/api/v1/weather/summary/", {"city": "karachi"}).status_code == 404


def test_catalog_overview(client, data):  # noqa: F811
    body = client.get("/api/v1/catalog/overview/").json()
    assert body["cities"] == 3 and body["price_observations"]["wholesale"] > 1000 and body["admin_url"] == "/admin/"
    assert {s["code"] for s in body["sources"]} >= {"amis", "open_meteo"}


def test_dashboard(client, data):  # noqa: F811
    F.regenerate_forecasts(FakeML())
    body = client.get("/api/v1/dashboard/", {"city": "lahore"}).json()
    items = {i["commodity"]: i for i in body["items"]}
    assert len(items) == 7 and body["market"] == "lahore_amis"
    t = items["tomato"]
    assert t["latest"]["date"] == "2026-11-30" and t["freshness"]["source"] == "amis"
    assert t["change_7d"]["from_date"] is not None and t["forecast"]["status"] == "served"
    assert items["sugar"]["latest"] is None and items["sugar"]["forecast"]["status"] == "unavailable"
    assert client.get("/api/v1/dashboard/", {"city": "karachi"}).status_code == 400


# ------------------------------------------------------------------------------------------- APP-07
@pytest.mark.parametrize("url", ["/api/v1/forecasts/", "/api/v1/models/", "/api/v1/health/", "/api/v1/dashboard/",
                                 "/api/v1/ingestion/runs/", "/api/v1/commodities/", "/api/v1/prices/latest/"])
@pytest.mark.django_db
def test_anonymous_cannot_mutate(client, url):
    for method in (client.post, client.put, client.patch, client.delete):
        assert method(url, {}).status_code == 405
    assert not SeriesForecastStatus.objects.exists()


def test_forecast_carries_its_own_series_check(tmp_path, client, data, monkeypatch):  # noqa: F811
    """ADR-0015: the forecast of a series shows that series' walk-forward check, not only the pooled figure."""
    import json
    registry.save_metadata(tmp_path, _meta("v1"))
    (tmp_path / "xgb_global" / "v1" / "series_metrics.json").write_text(json.dumps({
        "tomato|lahore_amis": {"1": {"mase": 0.71, "n": 180}, "2": {"mase": 0.8, "n": 178}, "4": {"mase": 1.04, "n": 175}}}))
    assert registry.promote(tmp_path, "xgb_global", "v1", by="test").passed
    F.sync_model_registry(tmp_path)
    monkeypatch.setattr(F, "today_pkt", lambda: date(2026, 12, 1))
    F.regenerate_forecasts(FakeML())
    m = client.get("/api/v1/forecasts/", {"commodity": "tomato", "market": "lahore_amis"}).json()["forecast"]["model"]
    assert m["series_metrics"]["1"] == {"mase": 0.71, "n": 180} and m["series_metrics"]["4"]["mase"] == 1.04
    assert m["series_evaluated"] == 1 and m["series_min_checks"] == 20
    assert m["metrics_by_horizon"]["1"]["mase"] == 0.9                      # the pooled figure is still there
    assert "series_metrics" not in client.get("/api/v1/models/").json()["models"][0]   # not leaked into the model list


def test_forecast_points_carry_the_80_percent_range(tmp_path, client, data, monkeypatch):  # noqa: F811
    import json
    registry.save_metadata(tmp_path, _meta("v1"))
    (tmp_path / "xgb_global" / "v1" / "interval_coverage.json").write_text(json.dumps(
        {"level": 0.8, "by_horizon": {"1": 0.822, "2": 0.81, "4": 0.812}}))
    assert registry.promote(tmp_path, "xgb_global", "v1", by="test").passed
    F.sync_model_registry(tmp_path)

    class RangeML(FakeML):
        def forecast(self, commodity, market, horizons=(1, 2, 4)):
            r = super().forecast(commodity, market, horizons)
            if r.ok is not None:
                for p in r.ok.points:
                    p.lower, p.upper = p.yhat - 5, p.yhat + 7
            return r

    monkeypatch.setattr(F, "today_pkt", lambda: date(2026, 12, 1))
    F.regenerate_forecasts(RangeML())
    fc = client.get("/api/v1/forecasts/", {"commodity": "tomato", "market": "lahore_amis"}).json()["forecast"]
    assert fc["points"][0] == {"horizon": 1, "target_week": "2026-12-02", "yhat": 101.0, "lower": 96.0, "upper": 108.0}
    assert fc["model"]["interval_coverage"]["by_horizon"]["1"] == 0.822
    F.regenerate_forecasts(FakeML())                                       # a point-only model: no range
    fc = client.get("/api/v1/forecasts/", {"commodity": "tomato", "market": "lahore_amis"}).json()["forecast"]
    assert fc["points"][0]["lower"] is None and fc["points"][0]["upper"] is None


def test_health_on_a_deployment_without_an_ml_service(client, data, settings):  # noqa: F811
    """Vercel (ADR-0016): no ML service next to the app; the weekly job makes the forecasts. Not an outage."""
    settings.ML_SERVICE_URL = ""
    body = client.get("/api/v1/health/").json()
    assert body["ml_service"]["status"] == "not_deployed" and body["database"] == "ok" and body["status"] == "ok"


def test_vercel_settings_allow_own_hosts_and_skip_the_ml_service(monkeypatch):
    """Vercel (ADR-0016): the deployment's own URLs are allowed; no ML service is assumed next to the app."""
    import importlib

    import config.settings as base
    for k, v in {"VERCEL": "1", "VERCEL_URL": "zariyaai-abc123-team.vercel.app",
                 "VERCEL_PROJECT_PRODUCTION_URL": "zariyaai.vercel.app"}.items():
        monkeypatch.setenv(k, v)
    monkeypatch.delenv("FASTAPI_ML_BASE_URL", raising=False)
    import dotenv
    monkeypatch.setattr(dotenv, "load_dotenv", lambda *a, **k: False)   # the developer's .env must not leak in
    try:
        s = importlib.reload(base)
        assert "zariyaai-abc123-team.vercel.app" in s.ALLOWED_HOSTS and "zariyaai.vercel.app" in s.ALLOWED_HOSTS
        assert "https://zariyaai-abc123-team.vercel.app" in s.CSRF_TRUSTED_ORIGINS
        assert ".vercel.app" not in s.ALLOWED_HOSTS and s.ML_SERVICE_URL == ""
    finally:
        monkeypatch.undo()
        importlib.reload(base)


def test_forecast_and_dashboard_report_the_series_unit(client, data):  # noqa: F811
    # bananas are sold per dozen: the forecast page must not call them per kg, even with no prices to read the unit from
    r = client.get("/api/v1/forecasts/", {"commodity": "banana", "market": "lahore_amis"})
    assert r.status_code == 200 and r.json()["unit"] == "pkr_per_dozen"
    assert client.get("/api/v1/forecasts/", {"commodity": "tomato", "market": "lahore_amis"}).json()["unit"] == "pkr_per_kg"
    items = {i["commodity"]: i for i in client.get("/api/v1/dashboard/", {"city": "lahore"}).json()["items"]}
    assert items["tomato"]["unit"] == "pkr_per_kg" and items["sugar"]["unit"] == "pkr_per_kg"   # sugar: from the catalog
