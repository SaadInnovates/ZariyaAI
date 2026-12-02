"""Weather ingestion (ADR-0013): Open-Meteo daily archive -> raw zone -> parse -> validate -> PostgreSQL.

- One request per city per calendar year (2008 -> yesterday = 19 requests per city), >= 5 s apart.
- Only days up to YESTERDAY (Asia/Karachi) are stored: today's value is still incomplete.
- Every payload goes to the immutable raw zone and is registered as a RawFetch (provenance).
- Loading is idempotent on (source, city, date); a changed value updates the row, bumps `revision` and points
  `raw_fetch` at the newer payload. Nulls (not yet available) are never filled in.
- Implausible values are rejected and logged as IngestionIssues; the rest of the payload is still loaded.
"""

from __future__ import annotations

import logging
import math
from datetime import date, timedelta
from decimal import Decimal
from typing import Callable, Iterable

import requests
from django.db import transaction

from apps.catalog.models import City
from apps.ingestion.jobs import Totals, _finish, _issue, close_stale_runs, job_lock
from apps.ingestion.models import IngestionRun
from apps.sources.models import DataSource, RawFetch
from apps.sources.services import register_raw_fetch
from apps.weather.models import WeatherDaily
from pipelines.ingestion.http import FetchError, HttpResult
from pipelines.ingestion.raw_store import get_raw_store
from pipelines.ingestion.sources import open_meteo as om
from zariya_common.utilities.timeutils import today_pkt

log = logging.getLogger("zariya.ingestion")

HISTORY_START = date(2008, 1, 1)          # same start as the AMIS history
VALUE_COLUMNS = ("temp_max_c", "temp_min_c", "temp_mean_c", "precipitation_mm")
TEMP_RANGE = (-30.0, 60.0)                # plausible for Punjab; outside = data error
MAX_DAILY_PRECIP_MM = 1000.0

WeatherFetcher = Callable[[float, float, date, date], HttpResult]


def year_chunks(start: date, end: date) -> list[tuple[date, date]]:
    """[start, end] split at calendar-year boundaries."""
    out, cur = [], start
    while cur <= end:
        last = min(date(cur.year, 12, 31), end)
        out.append((cur, last))
        cur = last + timedelta(days=1)
    return out


def _dec(v) -> Decimal | None:
    if v is None or (isinstance(v, float) and math.isnan(v)):
        return None
    return Decimal(str(v)).quantize(Decimal("0.1"))


def check_row(r: dict) -> list[str]:
    """Reasons a weather row is implausible (empty list = OK). Missing values are allowed."""
    flags = []
    for col in ("temp_max_c", "temp_min_c", "temp_mean_c"):
        v = r.get(col)
        if v is not None and not (TEMP_RANGE[0] <= v <= TEMP_RANGE[1]):
            flags.append(f"{col}_out_of_range")
    tmin, tmax, tmean = r.get("temp_min_c"), r.get("temp_max_c"), r.get("temp_mean_c")
    if tmin is not None and tmax is not None and tmin > tmax:
        flags.append("temp_min_gt_max")
    if tmean is not None and tmin is not None and tmax is not None and not (tmin - Decimal("0.1") <= tmean <= tmax + Decimal("0.1")):
        flags.append("temp_mean_outside_min_max")
    p = r.get("precipitation_mm")
    if p is not None and not (0 <= p <= MAX_DAILY_PRECIP_MM):
        flags.append("precipitation_out_of_range")
    return flags


def upsert_weather(rows: list[dict], *, source: DataSource, city: City, rf: RawFetch) -> tuple[int, int, int]:
    """Insert new days, update changed ones (revision + 1), leave identical ones. Returns (inserted, updated, unchanged)."""
    if not rows:
        return 0, 0, 0
    dates = [r["weather_date"] for r in rows]
    existing = {w.weather_date: w for w in WeatherDaily.objects.filter(
        source=source, city=city, weather_date__gte=min(dates), weather_date__lte=max(dates))}
    new, changed, unchanged = [], [], 0
    for r in rows:
        w = existing.get(r["weather_date"])
        if w is None:
            new.append(WeatherDaily(source=source, city=city, raw_fetch=rf, fetched_at=rf.fetched_at,
                                    **{k: r[k] for k in ("weather_date", *VALUE_COLUMNS)}))
        elif any(getattr(w, k) != r[k] for k in VALUE_COLUMNS):
            for k in VALUE_COLUMNS:
                setattr(w, k, r[k])
            w.raw_fetch, w.fetched_at, w.revision = rf, rf.fetched_at, w.revision + 1
            changed.append(w)
        else:
            unchanged += 1
    WeatherDaily.objects.bulk_create(new, batch_size=1000)
    if changed:
        WeatherDaily.objects.bulk_update(changed, [*VALUE_COLUMNS, "raw_fetch", "fetched_at", "revision", "updated_at"],
                                         batch_size=500)
    return len(new), len(changed), unchanged


def weather_cities(codes: Iterable[str] | None = None) -> list[City]:
    qs = City.objects.filter(latitude__isnull=False, longitude__isnull=False)
    if codes:
        qs = qs.filter(code__in=list(codes))
    return list(qs.order_by("code"))


def run_weather(*, start: date, end: date, mode: str, city_codes: Iterable[str] | None = None,
                fetcher: WeatherFetcher | None = None, store=None, today: date | None = None,
                max_consecutive_failures: int = 3) -> IngestionRun:
    """Load daily weather for every city with coordinates, `start` -> min(`end`, yesterday)."""
    today = today or today_pkt()
    end = min(end, today - timedelta(days=1))
    if start > end:
        raise ValueError(f"nothing to fetch: start {start} is after the last complete day {end}")
    store = store or get_raw_store()
    source = DataSource.objects.get(code=om.SOURCE_CODE)
    if not source.is_active:
        raise ValueError("source open_meteo is inactive - run load_catalog_seed (ADR-0013 activates it)")
    if fetcher is None:
        http = om.weather_http_client()
        fetcher = lambda lat, lon, s, e: om.fetch_daily(http, lat, lon, s, e)  # noqa: E731
    cities = weather_cities(city_codes)
    if not cities:
        raise ValueError("no city has coordinates - run load_catalog_seed first")
    chunks = year_chunks(start, end)
    with job_lock("ingest_weather"):
        close_stale_runs("ingest_weather")
        run = IngestionRun.objects.create(job_name=f"ingest_weather_{mode}", source=source, mode=mode, parameters={
            "start": start.isoformat(), "end": end.isoformat(), "cities": [c.code for c in cities],
            "requests_planned": len(chunks) * len(cities)})
        t = Totals()
        failures_in_row = 0
        try:
            for city in cities:
                lat, lon = float(city.latitude), float(city.longitude)
                for s, e in chunks:
                    t.pages += 1
                    try:
                        result = fetcher(lat, lon, s, e)
                    except (FetchError, requests.RequestException) as exc:
                        t.pages_failed += 1
                        failures_in_row += 1
                        _issue(run, "fetch_failed", f"{city.code} {s}..{e}: {exc}")
                        if failures_in_row >= max_consecutive_failures:
                            return _finish(run, t, IngestionRun.Status.FAILED,
                                           f"stopped after {failures_in_row} consecutive fetch failures (source unavailable?)")
                        continue
                    rec = store.save(om.SOURCE_CODE, result.content, extension="json", fetched_at=result.fetched_at,
                                     adapter_version=om.ADAPTER_VERSION,
                                     request={"method": result.method, "url": result.request_url,
                                              "params": result.params, "city": city.code,
                                              "start_date": s.isoformat(), "end_date": e.isoformat()},
                                     response={"status": result.status_code, "final_url": result.final_url,
                                               "headers": result.headers, "elapsed_seconds": result.elapsed_seconds,
                                               "attempts": result.attempts})
                    with transaction.atomic():
                        rf = register_raw_fetch(rec)
                        try:
                            if not result.ok:
                                raise om.OpenMeteoParseError(f"HTTP {result.status_code}: {result.text[:300]}")
                            parsed = om.parse_daily(result.content)
                        except om.OpenMeteoParseError as exc:
                            t.pages_failed += 1
                            failures_in_row += 1
                            rf.status = RawFetch.Status.FAILED
                            rf.save(update_fields=["status", "updated_at"])
                            _issue(run, "weather_parse_failed", f"{city.code} {s}..{e}: {exc}", rf)
                        else:
                            failures_in_row = 0
                            t.unpublished += parsed.empty_days
                            good = []
                            for rec_row in parsed.rows.to_dict("records"):
                                row = {"weather_date": rec_row["weather_date"],
                                       **{k: _dec(rec_row[k]) for k in VALUE_COLUMNS}}
                                if row["weather_date"] < s or row["weather_date"] > e:
                                    flags = ["date_outside_request"]
                                else:
                                    flags = check_row(row)
                                if flags:
                                    t.rejected += 1
                                    _issue(run, ",".join(flags), f"{city.code} {row['weather_date']}", rf,
                                           **{k: row[k] for k in VALUE_COLUMNS})
                                else:
                                    good.append(row)
                            t.rows_fetched += len(parsed.rows)
                            ins, upd, same = upsert_weather(good, source=source, city=city, rf=rf)
                            t.inserted, t.updated, t.unchanged = t.inserted + ins, t.updated + upd, t.unchanged + same
                            rf.status = RawFetch.Status.PARSED
                            rf.save(update_fields=["status", "updated_at"])
                    if failures_in_row >= max_consecutive_failures:
                        return _finish(run, t, IngestionRun.Status.FAILED,
                                       f"stopped after {failures_in_row} consecutive failures (source unavailable?)")
                log.info("weather %s done | inserted %d updated %d", city.code, t.inserted, t.updated)
        except KeyboardInterrupt:
            return _finish(run, t, IngestionRun.Status.PARTIAL, "interrupted by user (re-running is safe: idempotent)")
        except Exception as exc:
            _finish(run, t, IngestionRun.Status.FAILED, f"{type(exc).__name__}: {exc}")
            raise
        return _finish(run, t, IngestionRun.Status.PARTIAL if t.pages_failed else IngestionRun.Status.SUCCESS)
