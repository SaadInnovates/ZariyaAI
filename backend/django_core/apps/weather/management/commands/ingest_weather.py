"""Load daily weather (Open-Meteo, ADR-0013) for every city with coordinates.

Usage (repo root):
    uv run python backend/django_core/manage.py ingest_weather --mode backfill            # 2008-01-01 -> yesterday
    uv run python backend/django_core/manage.py ingest_weather --mode incremental         # last 14 days (re-check)
    uv run python backend/django_core/manage.py ingest_weather --mode backfill --start 2024-01-01 --cities lahore
Re-running is safe (idempotent). Data credit: "Weather data by Open-Meteo.com (CC BY 4.0)".
"""

from datetime import date, timedelta

from django.core.management.base import BaseCommand, CommandError

from apps.ingestion.jobs import JobAlreadyRunning
from apps.weather.jobs import HISTORY_START, run_weather
from zariya_common.utilities.timeutils import today_pkt


class Command(BaseCommand):
    help = "Load daily weather from Open-Meteo (non-commercial use, CC BY 4.0)."

    def add_arguments(self, parser):
        parser.add_argument("--mode", choices=["backfill", "incremental"], default="incremental")
        parser.add_argument("--start", type=date.fromisoformat, help="backfill start (default 2008-01-01)")
        parser.add_argument("--end", type=date.fromisoformat, help="last date (default and maximum: yesterday)")
        parser.add_argument("--days", type=int, default=14, help="incremental window (default 14 days)")
        parser.add_argument("--cities", help="comma-separated city codes (default: all with coordinates)")
        parser.add_argument("--skip-if-running", action="store_true")

    def handle(self, *args, mode, start, end, days, cities, skip_if_running, **opts):
        yesterday = today_pkt() - timedelta(days=1)
        end = end or yesterday
        if mode == "backfill":
            start = start or HISTORY_START
        else:
            start = start or (end - timedelta(days=days - 1))
        codes = [c.strip() for c in cities.split(",") if c.strip()] if cities else None
        try:
            run = run_weather(start=start, end=end, mode=mode, city_codes=codes)
        except JobAlreadyRunning as exc:
            if skip_if_running:
                self.stdout.write(f"skipped: {exc}")
                return
            raise CommandError(str(exc)) from exc
        except ValueError as exc:
            raise CommandError(str(exc)) from exc
        p = run.parameters
        self.stdout.write(f"Run #{run.pk}: {run.status} | {p.get('start')} -> {p.get('end')} | requests {p.get('pages')} "
                          f"(failed {p.get('pages_failed')}) | inserted {run.rows_inserted}, updated {run.rows_updated}, "
                          f"unchanged {run.rows_unchanged}, rejected {run.rows_rejected}, "
                          f"days not yet available {p.get('rows_unpublished')}")
        if run.error_summary:
            self.stdout.write(f"Error summary: {run.error_summary}")
        if run.status == "failed":
            raise CommandError("run failed - see IngestionRun in Django Admin")
