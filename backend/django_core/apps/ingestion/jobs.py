"""Ingestion jobs: source -> raw zone -> parse -> standardise -> validate -> dedup -> PostgreSQL.

Used by the `ingest_amis` / `ingest_pbs` management commands and by the scheduler.

Behaviour (see docs/ARCHITECTURE.md §3 and ADR-0004/0008):
- every payload is saved to the immutable raw zone and registered as a RawFetch (provenance);
- AMIS pages are parsed with the requested date; a page showing a different date is rejected;
- unmapped commodity names are summarised once per run (AMIS publishes ~136 commodities; only
  active catalog commodities are loaded), invalid rows are logged as IngestionIssues;
- loading is idempotent (natural key) with revision tracking (apps.prices.services);
- backfill is resumable: (market, date) pairs already parsed are skipped unless `refetch=True`;
- a run stops after `max_consecutive_failures` failed fetches in a row (source unavailable);
- only one run per job at a time (PostgreSQL advisory lock).
"""

from __future__ import annotations

import logging
import re
import time
from collections import Counter
from contextlib import contextmanager
from dataclasses import dataclass, field
from datetime import date, timedelta
from typing import Callable, Iterable, Iterator
from urllib.parse import urljoin

import pandas as pd
import requests
from bs4 import BeautifulSoup
from django.db import connection, transaction
from django.utils import timezone

from apps.catalog.models import Commodity, MarketAlias
from apps.catalog.services import build_catalog
from apps.ingestion.models import IngestionIssue, IngestionRun
from apps.prices.services import upsert_observations
from apps.sources.models import DataSource, RawFetch
from apps.sources.services import register_raw_fetch
from pipelines.ingestion.http import FetchError, HttpResult, PoliteHttpClient, RobotsDisallowed
from pipelines.ingestion.raw_store import RawStore, get_raw_store
from pipelines.ingestion.sources import amis, pbs
from pipelines.processing.dedup import deduplicate
from pipelines.processing.standardize import standardize
from pipelines.processing.transform import amis_city_view_to_interim, pbs_appendix_a_to_interim
from pipelines.processing.validate import validate
from zariya_common.utilities.timeutils import today_pkt

log = logging.getLogger("zariya.ingestion")


class JobAlreadyRunning(RuntimeError):
    pass


@contextmanager
def job_lock(name: str) -> Iterator[None]:
    """Session-level PostgreSQL advisory lock; no-op on SQLite (tests / offline dev)."""
    if connection.vendor != "postgresql":
        yield
        return
    with connection.cursor() as cur:
        cur.execute("SELECT pg_try_advisory_lock(hashtext(%s))", [name])
        if not cur.fetchone()[0]:
            raise JobAlreadyRunning(f"job {name!r} is already running")
    try:
        yield
    finally:
        with connection.cursor() as cur:
            cur.execute("SELECT pg_advisory_unlock(hashtext(%s))", [name])


@dataclass
class Totals:
    pages: int = 0
    pages_skipped: int = 0
    pages_failed: int = 0
    pages_empty: int = 0
    rows_fetched: int = 0
    inserted: int = 0
    updated: int = 0
    unchanged: int = 0
    rejected: int = 0
    unpublished: int = 0
    unmapped: Counter = field(default_factory=Counter)


def _issue(run: IngestionRun, code: str, message: str, raw_fetch: RawFetch | None = None, **raw_values) -> None:
    IngestionIssue.objects.create(run=run, code=code[:80], message=message[:2000], raw_fetch=raw_fetch,
                                  raw_values={k: str(v) for k, v in raw_values.items()})


def _process_rows(run: IngestionRun, interim: pd.DataFrame, rf: RawFetch, catalog, today: date, t: Totals,
                  only_commodities: set[str] | None = None) -> None:
    """standardise -> validate -> dedup -> upsert, recording issues and totals.
    `only_commodities` restricts loading to those codes (reprocessing); other names are then not reported as unmapped."""
    std, unmapped = standardize(interim, catalog)
    if only_commodities is not None:
        std = std[std.commodity_code.isin(only_commodities)]
    else:
        for _, u in unmapped.iterrows():
            t.unmapped[(u.reason, u.commodity_raw if "commodity" in u.reason else u.market_raw)] += 1
    if std.empty:
        return
    checked = validate(std, today=today)
    invalid = checked[checked.quality_status == "invalid"]
    for _, r in invalid.iterrows():
        _issue(run, ",".join(r.quality_flags), f"{r.commodity_code}@{r.market_code} {r.price_date}", rf,
               min=r.min_price, max=r.max_price, avg=r.avg_price, fqp=r.fqp_price)
    t.rejected += len(invalid)
    rows, superseded = deduplicate(checked[checked.quality_status != "invalid"])
    for _, r in superseded.iterrows():
        _issue(run, "superseded_in_batch", f"{r.commodity_code}@{r.market_code} {r.price_date}", rf)
    res = upsert_observations(rows, raw_fetches={rf.sha256: rf})
    t.inserted += res.inserted
    t.updated += res.updated
    t.unchanged += res.unchanged


def close_stale_runs(job_prefix: str) -> int:
    """Call while holding the job's lock: any run of this job still marked 'running' cannot be alive
    (a live run would hold the lock), so its process ended without finishing - e.g. the PC slept/restarted."""
    stale = IngestionRun.objects.filter(job_name__startswith=job_prefix, status=IngestionRun.Status.RUNNING)
    n = stale.update(status=IngestionRun.Status.PARTIAL, finished_at=timezone.now(),
                     error_summary="interrupted: the process ended without finishing (PC sleep/shutdown or killed); "
                                   "detected at the next start. Loaded rows are kept; re-running resumes.")
    if n:
        log.warning("closed %d interrupted %s run(s)", n, job_prefix)
    return n


def _finish(run: IngestionRun, t: Totals, status: str, error: str = "") -> IngestionRun:
    """Save the run's final status FIRST, then the unmapped-name summary (so a run never stays 'running')."""
    run.status = status
    run.finished_at = timezone.now()
    run.rows_fetched = t.rows_fetched
    run.rows_inserted, run.rows_updated, run.rows_unchanged, run.rows_rejected = t.inserted, t.updated, t.unchanged, t.rejected
    run.parameters = {**run.parameters, "pages": t.pages, "pages_skipped": t.pages_skipped,
                      "pages_failed": t.pages_failed, "pages_empty": t.pages_empty, "rows_unpublished": t.unpublished}
    run.error_summary = error[:4000]
    run.save()
    for (reason, name), n in sorted(t.unmapped.items(), key=lambda x: -x[1])[:200]:
        _issue(run, reason, f"{name!r} skipped on {n} page(s) - add an alias in Django Admin if it should be loaded",
               name=name, pages=n)
    log.info("%s finished: %s | pages %d (skipped %d, failed %d, empty %d) | inserted %d updated %d unchanged %d rejected %d",
             run.job_name, status, t.pages, t.pages_skipped, t.pages_failed, t.pages_empty,
             t.inserted, t.updated, t.unchanged, t.rejected)
    return run


# ------------------------------------------------------------------------------------------- AMIS
AmisFetcher = Callable[[int, date], HttpResult]


def amis_markets(codes: Iterable[str] | None = None) -> list[tuple[str, str, int]]:
    """(market_code, AMIS alias name, AMIS city id) for active markets with an AMIS alias."""
    qs = MarketAlias.objects.filter(source__code=amis.SOURCE_CODE, market__is_active=True).select_related("market")
    if codes:
        qs = qs.filter(market__code__in=list(codes))
    return [(a.market.code, a.alias, int(a.external_id)) for a in qs.order_by("market__code")]


def parsed_pages() -> set[tuple[int, str]]:
    """All (AMIS entity id, requested date) pairs already parsed - ONE query, so resuming is fast even
    against a remote database (was one query per page)."""
    metas = RawFetch.objects.filter(source__code=amis.SOURCE_CODE, status=RawFetch.Status.PARSED)         .values_list("request_meta", flat=True)
    return {(m.get("entity_id"), m.get("requested_date")) for m in metas if m}


def run_amis(*, dates: list[date], mode: str, market_codes: Iterable[str] | None = None, refetch: bool = False,
             fetcher: AmisFetcher | None = None, store: RawStore | None = None, today: date | None = None,
             max_consecutive_failures: int = 5, progress_every: int = 25,
             max_minutes: float | None = None) -> IngestionRun:
    """Ingest AMIS city-view pages for every (market, date). `dates` are processed in the given order."""
    today = today or today_pkt()
    store = store or get_raw_store()
    if fetcher is None:
        client = amis.AmisClient(PoliteHttpClient())
        fetcher = lambda entity_id, d: client.fetch_prices(amis.SEARCH_BY_CITY, entity_id, d).result  # noqa: E731
    source = DataSource.objects.get(code=amis.SOURCE_CODE)
    markets = amis_markets(market_codes)
    if not markets:
        raise ValueError("no active AMIS markets found - run load_catalog_seed first")
    catalog = build_catalog()
    job = f"ingest_amis_{mode}"
    with job_lock("ingest_amis"):
        close_stale_runs("ingest_amis")
        run = IngestionRun.objects.create(job_name=job, source=source, mode=mode, parameters={
            "dates": [dates[0].isoformat(), dates[-1].isoformat()] if dates else [], "n_dates": len(dates),
            "markets": [m[0] for m in markets], "refetch": refetch})
        t = Totals()
        failures_in_row = 0
        total_pages = len(dates) * len(markets)
        done_pages = set() if refetch else parsed_pages()
        started = time.monotonic()
        try:
            for d in dates:
                for market_code, alias_name, entity_id in markets:
                    if max_minutes is not None and (time.monotonic() - started) / 60 >= max_minutes:
                        return _finish(run, t, IngestionRun.Status.PARTIAL,
                                       f"time budget of {max_minutes:g} min reached at {d} - re-run to continue")
                    if (entity_id, d.isoformat()) in done_pages:
                        t.pages_skipped += 1
                        continue
                    t.pages += 1
                    try:
                        result = fetcher(entity_id, d)
                    except (FetchError, RobotsDisallowed, requests.RequestException) as exc:
                        t.pages_failed += 1
                        failures_in_row += 1
                        _issue(run, "fetch_failed", f"{market_code} {d}: {exc}")
                        if failures_in_row >= max_consecutive_failures:
                            return _finish(run, t, IngestionRun.Status.FAILED,
                                           f"stopped after {failures_in_row} consecutive fetch failures (source unavailable?)")
                        continue
                    rec = store.save(amis.SOURCE_CODE, result.content, extension="html", fetched_at=result.fetched_at,
                                     publication_date=d, adapter_version=amis.ADAPTER_VERSION,
                                     request={"method": result.method, "url": result.request_url,
                                              "search_type": amis.SEARCH_BY_CITY, "entity_id": entity_id,
                                              "requested_date": d.isoformat(), "form_keys": result.form_keys},
                                     response=amis.raw_response_meta(result))
                    with transaction.atomic():
                        rf = register_raw_fetch(rec)
                        if not result.ok:
                            t.pages_failed += 1
                            failures_in_row += 1
                            rf.status = RawFetch.Status.FAILED
                            rf.save(update_fields=["status", "updated_at"])
                            _issue(run, "http_error", f"{market_code} {d}: HTTP {result.status_code}", rf)
                        else:
                            try:
                                _, grid = amis.parse_price_grid(result.text, expected_date=d)
                            except amis.AmisParseError as exc:
                                t.pages_failed += 1
                                failures_in_row += 1
                                rf.status = RawFetch.Status.FAILED
                                rf.save(update_fields=["status", "updated_at"])
                                _issue(run, type(exc).__name__, f"{market_code} {d}: {exc}", rf)
                            else:
                                failures_in_row = 0
                                if grid.empty:
                                    t.pages_empty += 1
                                interim, unpublished = amis_city_view_to_interim(
                                    grid, price_date=d, market_raw=alias_name, raw_sha256=rec.sha256,
                                    fetched_at=result.fetched_at)
                                t.unpublished += unpublished
                                t.rows_fetched += len(interim)
                                _process_rows(run, interim, rf, catalog, today, t)
                                rf.status = RawFetch.Status.PARSED
                                rf.save(update_fields=["status", "updated_at"])
                    if failures_in_row >= max_consecutive_failures:
                        return _finish(run, t, IngestionRun.Status.FAILED,
                                       f"stopped after {failures_in_row} consecutive failures (source unavailable?)")
                    done = t.pages + t.pages_skipped
                    if t.pages and t.pages % progress_every == 0:
                        rate = (time.monotonic() - started) / t.pages
                        eta_min = rate * (total_pages - done) / 60
                        log.info("progress %d/%d pages (date %s) | inserted %d | ETA ~%.0f min",
                                 done, total_pages, d, t.inserted, eta_min)
        except KeyboardInterrupt:
            return _finish(run, t, IngestionRun.Status.PARTIAL, "interrupted by user (resume by re-running the same command)")
        except Exception as exc:  # unexpected - record, then re-raise so it is visible
            _finish(run, t, IngestionRun.Status.FAILED, f"{type(exc).__name__}: {exc}")
            raise
        status = IngestionRun.Status.PARTIAL if t.pages_failed else IngestionRun.Status.SUCCESS
        return _finish(run, t, status)


def run_amis_reprocess(*, commodity_codes: Iterable[str], store=None, today: date | None = None,
                       max_minutes: float | None = None, workers: int = 8, progress_every: int = 200) -> IngestionRun:
    """Load `commodity_codes` from AMIS pages ALREADY in the raw zone - no request to AMIS.

    Used when commodities are added to the catalog after the history was downloaded. Pages are processed in
    RawFetch id order; the last finished id is checkpointed in the run's parameters every `progress_every` pages,
    so a re-run with the same commodity set resumes after it. Loading is idempotent (natural key), so overlap
    after a crash is harmless. Payloads are downloaded from storage by `workers` threads; database writes stay
    in this thread.
    """
    from concurrent.futures import ThreadPoolExecutor

    codes = sorted(set(commodity_codes))
    if not codes:
        raise ValueError("no commodity codes given")
    today = today or today_pkt()
    store = store or get_raw_store()
    source = DataSource.objects.get(code=amis.SOURCE_CODE)
    alias_by_entity = {entity: alias for _, alias, entity in amis_markets()}
    catalog = build_catalog()
    known = set(Commodity.objects.filter(code__in=codes, is_active=True).values_list("code", flat=True))
    if unknown := set(codes) - known:
        raise ValueError(f"not active in the catalog: {sorted(unknown)} - run load_catalog_seed first")
    with job_lock("ingest_amis"):
        close_stale_runs("ingest_amis")
        previous = [r.parameters.get("last_raw_fetch_id", 0) for r in
                    IngestionRun.objects.filter(job_name="ingest_amis_reprocess", parameters__commodities=codes)]
        start_after = max(previous, default=0)
        pages = list(RawFetch.objects.filter(source=source, status=RawFetch.Status.PARSED, id__gt=start_after)
                     .order_by("id").only("id", "sha256", "request_meta", "fetched_at"))
        run = IngestionRun.objects.create(job_name="ingest_amis_reprocess", source=source, mode=IngestionRun.Mode.REPROCESS,
                                          parameters={"commodities": codes, "start_after_raw_fetch_id": start_after,
                                                      "pages_to_process": len(pages), "last_raw_fetch_id": start_after})
        t = Totals()
        started = time.monotonic()
        only = set(codes)

        def load(rf: RawFetch) -> tuple[RawFetch, bytes | Exception]:
            try:
                return rf, store.read_by_hash(amis.SOURCE_CODE, rf.sha256)
            except Exception as exc:  # recorded per page below
                return rf, exc

        try:
            with ThreadPoolExecutor(max_workers=workers) as pool:
                for rf, content in pool.map(load, pages):
                    if max_minutes is not None and (time.monotonic() - started) / 60 >= max_minutes:
                        pool.shutdown(wait=False, cancel_futures=True)
                        return _finish(run, t, IngestionRun.Status.PARTIAL,
                                       f"time budget of {max_minutes:g} min reached after raw fetch id "
                                       f"{run.parameters['last_raw_fetch_id']} - re-run to continue")
                    t.pages += 1
                    meta = rf.request_meta or {}
                    alias = alias_by_entity.get(meta.get("entity_id"))
                    if isinstance(content, Exception) or alias is None or not meta.get("requested_date"):
                        t.pages_failed += 1
                        _issue(run, "reprocess_failed", f"raw fetch {rf.id}: "
                               f"{content if isinstance(content, Exception) else 'unknown market or date in request_meta'}", rf)
                    else:
                        d = date.fromisoformat(meta["requested_date"])
                        try:
                            _, grid = amis.parse_price_grid(content.decode("utf-8"), expected_date=d)
                        except amis.AmisParseError as exc:
                            t.pages_failed += 1
                            _issue(run, type(exc).__name__, f"raw fetch {rf.id} {d}: {exc}", rf)
                        else:
                            if grid.empty:
                                t.pages_empty += 1
                            interim, unpublished = amis_city_view_to_interim(
                                grid, price_date=d, market_raw=alias, raw_sha256=rf.sha256, fetched_at=rf.fetched_at)
                            t.unpublished += unpublished
                            t.rows_fetched += len(interim)
                            with transaction.atomic():
                                _process_rows(run, interim, rf, catalog, today, t, only_commodities=only)
                    run.parameters["last_raw_fetch_id"] = rf.id
                    if t.pages % progress_every == 0:
                        run.save(update_fields=["parameters"])
                        rate = (time.monotonic() - started) / t.pages
                        log.info("reprocess %d/%d pages | inserted %d | ETA ~%.0f min", t.pages, len(pages), t.inserted,
                                 rate * (len(pages) - t.pages) / 60)
        except KeyboardInterrupt:
            return _finish(run, t, IngestionRun.Status.PARTIAL, "interrupted by user (re-run to resume)")
        except Exception as exc:
            _finish(run, t, IngestionRun.Status.FAILED, f"{type(exc).__name__}: {exc}")
            raise
        return _finish(run, t, IngestionRun.Status.PARTIAL if t.pages_failed else IngestionRun.Status.SUCCESS)


def daterange_newest_first(start: date, end: date, step_days: int = 1) -> list[date]:
    """Dates from `end` back to `start`. step_days=7 gives one date per week (same weekday as `end`)."""
    if step_days < 1:
        raise ValueError("step_days must be >= 1")
    return [end - timedelta(days=i) for i in range(0, (end - start).days + 1, step_days)]


# ------------------------------------------------------------------------------------------- PBS
def run_pbs(*, http: PoliteHttpClient | None = None, store: RawStore | None = None,
            today: date | None = None) -> IngestionRun:
    """Download the latest weekly SPI annex linked on the PBS price page and load Appendix-A (retail)."""
    http = http or PoliteHttpClient()
    store = store or get_raw_store()
    today = today or today_pkt()
    source = DataSource.objects.get(code=pbs.SOURCE_CODE)
    catalog = build_catalog()
    with job_lock("ingest_pbs"):
        close_stale_runs("ingest_pbs")
        run = IngestionRun.objects.create(job_name="ingest_pbs_weekly", source=source, mode=IngestionRun.Mode.INCREMENTAL)
        t = Totals()
        try:
            page = http.get(pbs.PRICE_PAGE_URL)
            soup = BeautifulSoup(page.text, "lxml")
            links = [(a.get_text(" ", strip=True), urljoin(page.final_url, a["href"])) for a in soup.find_all("a", href=True)]
            annex = [(txt, url) for txt, url in links if re.search(r"Annexure for week ended", txt, re.I)]
            if not annex:
                return _finish(run, t, IngestionRun.Status.FAILED, "no 'Annexure for week ended' link found on the PBS page")
            label, url = annex[0]
            m = re.search(r"(\d{2})-(\d{2})-(\d{4})", label)
            week = date(int(m.group(3)), int(m.group(2)), int(m.group(1))) if m else None
            res = http.get(url)
            t.pages = 1
            rec = store.save(pbs.SOURCE_CODE, res.content, extension="xlsx", fetched_at=res.fetched_at,
                             publication_date=week, adapter_version=pbs.ADAPTER_VERSION,
                             request={"method": "GET", "url": url, "link_text": label},
                             response={"status": res.status_code, "headers": res.headers})
            with transaction.atomic():
                rf = register_raw_fetch(rec)
                if not res.ok:
                    t.pages_failed = 1
                    return _finish(run, t, IngestionRun.Status.FAILED, f"HTTP {res.status_code} for {url}")
                price_date, table = pbs.parse_spi_appendix_a(res.content)
                interim, t.unpublished = pbs_appendix_a_to_interim(table, price_date=price_date, raw_sha256=rec.sha256,
                                                                   fetched_at=res.fetched_at, publication_date=week)
                t.rows_fetched = len(interim)
                _process_rows(run, interim, rf, catalog, today, t)
                rf.status = RawFetch.Status.PARSED
                rf.save(update_fields=["status", "updated_at"])
        except (FetchError, RobotsDisallowed, pbs.PbsParseError) as exc:
            t.pages_failed += 1
            return _finish(run, t, IngestionRun.Status.FAILED, f"{type(exc).__name__}: {exc}")
        except Exception as exc:  # unexpected - record, then re-raise so it is visible
            _finish(run, t, IngestionRun.Status.FAILED, f"{type(exc).__name__}: {exc}")
            raise
        return _finish(run, t, IngestionRun.Status.SUCCESS)
