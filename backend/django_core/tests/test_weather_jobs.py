"""run_weather orchestration with a fake fetcher serving SYNTHETIC Open-Meteo payloads (no network)."""

import json
from datetime import date, datetime, timedelta, timezone
from decimal import Decimal

import pytest
from django.core.management import call_command

from apps.catalog.models import City
from apps.ingestion.models import IngestionIssue
from apps.sources.freshness_service import source_freshness
from apps.sources.models import DataSource, RawFetch
from apps.weather.jobs import check_row, run_weather, year_chunks
from apps.weather.models import WeatherDaily
from pipelines.ingestion.http import FetchError, HttpResult
from pipelines.ingestion.raw_store import RawStore

TODAY = date(2026, 12, 2)


def synthetic(start: date, end: date, *, tmax=lambda d: 20.0 + d.day % 5, null_from: date | None = None,
              status: int = 200) -> HttpResult:
    days = [start + timedelta(days=i) for i in range((end - start).days + 1)]
    def val(d, v):
        return None if null_from and d >= null_from else v
    body = {"latitude": 31.53, "longitude": 74.39, "timezone": "Asia/Karachi",
            "daily_units": {"temperature_2m_max": "°C", "temperature_2m_min": "°C", "temperature_2m_mean": "°C",
                            "precipitation_sum": "mm"},
            "daily": {"time": [d.isoformat() for d in days],
                      "temperature_2m_max": [val(d, tmax(d)) for d in days],
                      "temperature_2m_min": [val(d, 10.0) for d in days],
                      "temperature_2m_mean": [val(d, 15.0) for d in days],
                      "precipitation_sum": [val(d, 0.0 if d.day % 3 else 1.5) for d in days]}}
    return HttpResult(method="GET", request_url="https://archive-api.open-meteo.com/v1/archive", final_url="x",
                      status_code=status, content=json.dumps(body, ensure_ascii=False).encode("utf-8"),
                      content_type="application/json", headers={},
                      fetched_at=datetime(2026, 12, 2, 6, tzinfo=timezone.utc), elapsed_seconds=0.1, attempts=1,
                      params={"start_date": start.isoformat(), "end_date": end.isoformat()})


class FakeFetcher:
    def __init__(self, make=synthetic):
        self.calls, self.make = [], make

    def __call__(self, lat, lon, start, end):
        self.calls.append((lat, lon, start, end))
        out = self.make(start, end)
        if isinstance(out, Exception):
            raise out
        return out


@pytest.fixture
def seeded(db):
    call_command("load_catalog_seed")


def test_seed_gives_cities_coordinates_and_activates_source(seeded):
    assert City.objects.filter(latitude__isnull=False).count() == 3
    assert DataSource.objects.get(code="open_meteo").is_active


def test_year_chunks():
    assert year_chunks(date(2024, 12, 30), date(2026, 1, 2)) == [
        (date(2024, 12, 30), date(2024, 12, 31)), (date(2025, 1, 1), date(2025, 12, 31)),
        (date(2026, 1, 1), date(2026, 1, 2))]


def test_backfill_loads_until_yesterday_and_is_idempotent(seeded, tmp_path):
    f = FakeFetcher()
    run = run_weather(start=date(2025, 12, 20), end=TODAY, mode="backfill", city_codes=["lahore"], fetcher=f,
                      store=RawStore(tmp_path), today=TODAY)
    assert run.status == "success"
    # today's (incomplete) value is never requested or stored; 2 year chunks -> 2 requests
    assert [c[2:] for c in f.calls] == [(date(2025, 12, 20), date(2025, 12, 31)), (date(2026, 1, 1), date(2026, 12, 1))]
    lahore = City.objects.get(code="lahore")
    assert f.calls[0][:2] == (float(lahore.latitude), float(lahore.longitude))   # coordinates come from the DB
    assert WeatherDaily.objects.count() == run.rows_inserted == 12 + 335
    assert WeatherDaily.objects.latest("weather_date").weather_date == date(2026, 12, 1)
    w = WeatherDaily.objects.get(weather_date=date(2026, 1, 3))
    assert (w.temp_max_c, w.temp_min_c, w.precipitation_mm) == (Decimal("23.0"), Decimal("10.0"), Decimal("1.5"))
    assert w.raw_fetch.status == "parsed" and w.raw_fetch.source.code == "open_meteo"   # provenance

    again = run_weather(start=date(2025, 12, 20), end=TODAY, mode="backfill", city_codes=["lahore"],
                        fetcher=FakeFetcher(), store=RawStore(tmp_path), today=TODAY)
    assert (again.rows_inserted, again.rows_updated, again.rows_unchanged) == (0, 0, 347)
    assert WeatherDaily.objects.count() == 347
    assert RawFetch.objects.filter(source__code="open_meteo").count() == 2   # identical payloads stored once


def test_revised_value_updates_row_with_revision(seeded, tmp_path):
    store = RawStore(tmp_path)
    run_weather(start=date(2026, 11, 20), end=TODAY, mode="incremental", city_codes=["lahore"], fetcher=FakeFetcher(),
                store=store, today=TODAY)
    first_rf = WeatherDaily.objects.get(weather_date=date(2026, 11, 30)).raw_fetch_id
    revised = FakeFetcher(lambda s, e: synthetic(s, e, tmax=lambda d: 30.0 if d == date(2026, 11, 30) else 20.0 + d.day % 5))
    run = run_weather(start=date(2026, 11, 20), end=TODAY, mode="incremental", city_codes=["lahore"], fetcher=revised,
                      store=store, today=TODAY)
    assert (run.rows_updated, run.rows_unchanged) == (1, 11)
    w = WeatherDaily.objects.get(weather_date=date(2026, 11, 30))
    assert w.temp_max_c == Decimal("30.0") and w.revision == 1 and w.raw_fetch_id != first_rf


def test_unavailable_days_are_not_stored(seeded, tmp_path):
    f = FakeFetcher(lambda s, e: synthetic(s, e, null_from=date(2026, 11, 29)))
    run = run_weather(start=date(2026, 11, 20), end=TODAY, mode="incremental", city_codes=["lahore"], fetcher=f,
                      store=RawStore(tmp_path), today=TODAY)
    assert run.status == "success" and run.parameters["rows_unpublished"] == 3
    assert WeatherDaily.objects.latest("weather_date").weather_date == date(2026, 11, 28)


def test_implausible_values_rejected_and_logged(seeded, tmp_path):
    f = FakeFetcher(lambda s, e: synthetic(s, e, tmax=lambda d: 75.0 if d == date(2026, 11, 25) else 20.0))
    run = run_weather(start=date(2026, 11, 20), end=TODAY, mode="incremental", city_codes=["lahore"], fetcher=f,
                      store=RawStore(tmp_path), today=TODAY)
    assert run.rows_rejected == 1 and run.rows_inserted == 11
    assert IngestionIssue.objects.filter(run=run, code__contains="temp_max_c_out_of_range").count() == 1
    assert not WeatherDaily.objects.filter(weather_date=date(2026, 11, 25)).exists()


def test_check_row_rules():
    ok = {"temp_max_c": Decimal("20"), "temp_min_c": Decimal("10"), "temp_mean_c": Decimal("15"),
          "precipitation_mm": Decimal("0")}
    assert check_row(ok) == []
    assert check_row({**ok, "temp_min_c": Decimal("25")}) == ["temp_min_gt_max", "temp_mean_outside_min_max"]
    assert check_row({**ok, "precipitation_mm": Decimal("-1")}) == ["precipitation_out_of_range"]
    assert check_row({**ok, "temp_max_c": None, "temp_mean_c": None}) == []      # missing values are allowed


def test_http_errors_and_outage_stop_the_run(seeded, tmp_path):
    bad = FakeFetcher(lambda s, e: synthetic(s, e, status=400))
    run = run_weather(start=date(2026, 11, 20), end=TODAY, mode="incremental", fetcher=bad, store=RawStore(tmp_path),
                      today=TODAY)
    assert run.status == "failed" and WeatherDaily.objects.count() == 0
    assert IngestionIssue.objects.filter(run=run, code="weather_parse_failed").count() == 3

    down = FakeFetcher(lambda s, e: FetchError("timeout"))
    run2 = run_weather(start=date(2024, 1, 1), end=TODAY, mode="backfill", city_codes=["lahore"], fetcher=down,
                       store=RawStore(tmp_path), today=TODAY)
    assert run2.status == "failed" and len(down.calls) == 3          # stops after 3 consecutive failures


def test_freshness_uses_weather_days(seeded, tmp_path):
    run_weather(start=date(2026, 11, 20), end=TODAY, mode="incremental", city_codes=["lahore"], fetcher=FakeFetcher(),
                store=RawStore(tmp_path), today=TODAY)
    f = source_freshness(DataSource.objects.get(code="open_meteo"), today=TODAY)
    assert f.latest_observation_date == date(2026, 12, 1) and f.status == "fresh"


def test_command_rejects_inactive_source(seeded):
    DataSource.objects.filter(code="open_meteo").update(is_active=False)
    with pytest.raises(ValueError, match="inactive"):
        run_weather(start=date(2026, 11, 20), end=TODAY, mode="incremental", fetcher=FakeFetcher(), today=TODAY)
