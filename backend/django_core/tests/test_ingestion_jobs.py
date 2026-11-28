"""run_amis orchestration tests with a fake fetcher serving the real (trimmed) AMIS fixture."""

from datetime import date, datetime, timezone
from pathlib import Path

import pytest
from django.core.management import call_command

from apps.ingestion.jobs import daterange_newest_first, run_amis
from apps.ingestion.models import IngestionIssue
from apps.prices.models import PriceObservation
from apps.sources.freshness_service import source_freshness
from apps.sources.models import DataSource, RawFetch
from pipelines.ingestion.http import FetchError, HttpResult
from pipelines.ingestion.raw_store import RawStore

FIX = (Path(__file__).resolve().parents[3] / "pipelines" / "tests" / "fixtures" / "amis"
       / "city_lahore_2026-11-26.html").read_text(encoding="utf-8")
TODAY = date(2026, 11, 27)


def page_for(d: date, *, html: str = FIX, status: int = 200) -> HttpResult:
    body = html.replace("Dated:26-11-2026", f"Dated:{d:%d-%m-%Y}")
    return HttpResult(method="POST", request_url="http://www.amis.pk/ViewPrices.aspx", final_url="x", status_code=status,
                      content=body.encode("utf-8"), content_type="text/html", headers={},
                      fetched_at=datetime(2026, 11, 27, 6, tzinfo=timezone.utc), elapsed_seconds=0.1, attempts=1)


class FakeFetcher:
    def __init__(self, override=None):
        self.calls = []
        self.override = override or {}

    def __call__(self, entity_id, d):
        self.calls.append((entity_id, d))
        out = self.override.get((entity_id, d))
        if isinstance(out, Exception):
            raise out
        return out or page_for(d)


@pytest.fixture
def seeded(db):
    call_command("load_catalog_seed")


def test_backfill_loads_and_resumes(seeded, tmp_path):
    dates = daterange_newest_first(date(2026, 11, 25), date(2026, 11, 26))
    f = FakeFetcher()
    run = run_amis(dates=dates, mode="backfill", market_codes=["lahore_amis"], fetcher=f,
                   store=RawStore(tmp_path), today=TODAY)
    assert run.status == "success" and run.rows_inserted > 0
    assert len(f.calls) == 2
    n_obs = PriceObservation.objects.count()
    assert RawFetch.objects.filter(status="parsed").count() == 2
    # unmapped AMIS commodities are summarised once per name, not per row
    assert IngestionIssue.objects.filter(run=run, code="unmapped_commodity").count() > 0

    f2 = FakeFetcher()
    again = run_amis(dates=dates, mode="backfill", market_codes=["lahore_amis"], fetcher=f2,
                     store=RawStore(tmp_path), today=TODAY)
    assert f2.calls == []                                  # resumed: nothing re-fetched
    assert again.parameters["pages_skipped"] == 2
    assert PriceObservation.objects.count() == n_obs


def test_refetch_is_idempotent_and_detects_revisions(seeded, tmp_path):
    d = date(2026, 11, 26)
    run_amis(dates=[d], mode="incremental", market_codes=["lahore_amis"], fetcher=FakeFetcher(),
             store=RawStore(tmp_path), today=TODAY)
    same = run_amis(dates=[d], mode="incremental", market_codes=["lahore_amis"], refetch=True,
                    fetcher=FakeFetcher(), store=RawStore(tmp_path), today=TODAY)
    assert (same.rows_inserted, same.rows_updated) == (0, 0) and same.rows_unchanged > 0

    revised = page_for(d, html=FIX.replace("27000", "26000", 1))
    later = HttpResult(**{**revised.__dict__, "fetched_at": datetime(2026, 11, 27, 9, tzinfo=timezone.utc)})
    rev = run_amis(dates=[d], mode="incremental", market_codes=["lahore_amis"], refetch=True,
                   fetcher=FakeFetcher({(1, d): later}), store=RawStore(tmp_path), today=TODAY)
    assert rev.rows_updated == 1
    assert PriceObservation.objects.get(commodity__code="rice_basmati_super").revision == 1


def test_date_mismatch_and_http_errors_are_logged_not_loaded(seeded, tmp_path):
    d1, d2 = date(2026, 11, 26), date(2026, 11, 25)
    f = FakeFetcher({(1, d1): page_for(date(2026, 11, 20)),          # server returned another day
                     (1, d2): page_for(d2, status=500)})
    run = run_amis(dates=[d1, d2], mode="backfill", market_codes=["lahore_amis"], fetcher=f,
                   store=RawStore(tmp_path), today=TODAY)
    assert run.status == "partial" and run.rows_inserted == 0
    codes = set(IngestionIssue.objects.filter(run=run).values_list("code", flat=True))
    assert {"AmisDateMismatch", "http_error"} <= codes
    assert PriceObservation.objects.count() == 0


def test_stops_after_consecutive_failures_and_freshness_reports_unavailable(seeded, tmp_path):
    dates = daterange_newest_first(date(2026, 11, 20), date(2026, 11, 26))
    f = FakeFetcher({(1, d): FetchError("down") for d in dates})
    for _ in range(3):
        run = run_amis(dates=dates, mode="backfill", market_codes=["lahore_amis"], fetcher=f,
                       store=RawStore(tmp_path), today=TODAY, max_consecutive_failures=3)
        assert run.status == "failed" and "consecutive" in run.error_summary
    assert len(f.calls) == 9  # 3 attempts per run, then it stops
    assert source_freshness(DataSource.objects.get(code="amis"), today=TODAY).status == "source_unavailable"


def test_empty_page_counts_as_parsed_without_rows(seeded, tmp_path):
    import re
    empty = re.sub(r"(Dated:26-11-2026.*?</tr>).*?(</table>)", r"\1\2", FIX, count=1, flags=re.S)
    d = date(2012, 1, 15)
    run = run_amis(dates=[d], mode="backfill", market_codes=["lahore_amis"],
                   fetcher=FakeFetcher({(1, d): page_for(d, html=empty)}), store=RawStore(tmp_path), today=TODAY)
    assert run.status == "success" and run.parameters["pages_empty"] == 1 and run.rows_inserted == 0
    assert RawFetch.objects.filter(status="parsed", request_meta__requested_date="2012-01-15").exists()


def test_freshness_after_load(seeded, tmp_path):
    run_amis(dates=[date(2026, 11, 26)], mode="incremental", market_codes=["lahore_amis"], fetcher=FakeFetcher(),
             store=RawStore(tmp_path), today=TODAY)
    f = source_freshness(DataSource.objects.get(code="amis"), today=TODAY)
    assert f.status == "fresh" and f.latest_observation_date == date(2026, 11, 26)


def test_unexpected_network_error_on_a_page_does_not_crash_the_run(seeded, tmp_path):
    import requests
    d1, d2 = date(2026, 11, 26), date(2026, 11, 25)
    f = FakeFetcher({(1, d1): requests.exceptions.ChunkedEncodingError("Connection broken")})
    run = run_amis(dates=[d1, d2], mode="backfill", market_codes=["lahore_amis"], fetcher=f,
                   store=RawStore(tmp_path), today=TODAY)
    assert run.status == "partial" and run.parameters["pages_failed"] == 1 and run.rows_inserted > 0


def test_interrupted_run_is_closed_at_next_start(seeded, tmp_path):
    from apps.ingestion.models import IngestionRun
    ghost = IngestionRun.objects.create(job_name="ingest_amis_backfill", mode="backfill",
                                        source=DataSource.objects.get(code="amis"))  # status defaults to running
    run_amis(dates=[date(2026, 11, 26)], mode="incremental", market_codes=["lahore_amis"], fetcher=FakeFetcher(),
             store=RawStore(tmp_path), today=TODAY)
    ghost.refresh_from_db()
    assert ghost.status == "partial" and "interrupted" in ghost.error_summary and ghost.finished_at is not None
