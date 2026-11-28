"""Ingest AMIS wholesale prices.

Examples (repo root):
  # daily update: re-fetch the last 3 days (AMIS rates arrive during the day and can change)
  uv run python backend/django_core/manage.py ingest_amis --mode incremental

  # history download, newest dates first, resumable (already parsed pages are skipped)
  uv run python backend/django_core/manage.py ingest_amis --mode backfill --start 2019-01-01 --end 2026-11-26

  # older history sampled weekly (one date per week; daily gaps can be filled later - resumable)
  uv run python backend/django_core/manage.py ingest_amis --mode backfill --start 2008-01-01 --end 2018-12-26 --step-days 7

  # only some markets
  uv run python backend/django_core/manage.py ingest_amis --mode backfill --start 2026-11-01 --end 2026-11-26 --markets lahore_amis

Requests are spaced >= INGESTION_MIN_SECONDS_BETWEEN_REQUESTS (default 5 s). Ctrl+C stops safely;
re-running the same command continues where it stopped.
"""

from datetime import date, timedelta

from django.core.management.base import BaseCommand, CommandError

from apps.ingestion.jobs import JobAlreadyRunning, daterange_newest_first, run_amis
from zariya_common.utilities.timeutils import today_pkt


class Command(BaseCommand):
    help = "Ingest AMIS city-view wholesale prices (incremental or resumable backfill)."

    def add_arguments(self, parser):
        parser.add_argument("--mode", choices=["incremental", "backfill"], required=True)
        parser.add_argument("--days", type=int, default=3, help="incremental: how many recent days to (re)fetch")
        parser.add_argument("--start", type=date.fromisoformat, help="backfill: first date (YYYY-MM-DD)")
        parser.add_argument("--end", type=date.fromisoformat, help="backfill: last date (default: yesterday PKT)")
        parser.add_argument("--markets", help="comma-separated market codes (default: all active AMIS markets)")
        parser.add_argument("--refetch", action="store_true", help="backfill: also re-fetch pages already parsed")
        parser.add_argument("--skip-if-running", action="store_true",
                            help="exit successfully (no-op) if another AMIS job holds the lock, e.g. a backfill")
        parser.add_argument("--max-minutes", type=float, default=None,
                            help="stop cleanly after N minutes (status partial; re-run resumes) - for CI time limits")
        parser.add_argument("--step-days", type=int, default=1,
                            help="backfill: sample every N days (7 = weekly; older history for the MVP)")

    def handle(self, *args, mode, days, start, end, markets, refetch, step_days, max_minutes, skip_if_running, **opts):
        today = today_pkt()
        if mode == "incremental":
            dates = [today - timedelta(days=i) for i in range(days)]  # newest first, includes today
            refetch = True  # recent days are always re-fetched to catch late/revised rates
        else:
            if not start:
                raise CommandError("--start is required for --mode backfill")
            end = end or (today - timedelta(days=1))
            if start > end:
                raise CommandError("--start must be <= --end")
            dates = daterange_newest_first(start, end, step_days)
        market_codes = [m.strip() for m in markets.split(",")] if markets else None
        self.stdout.write(f"AMIS {mode}: {len(dates)} dates ({dates[-1]} .. {dates[0]}), markets={market_codes or 'all'}")
        try:
            run = run_amis(dates=dates, mode=mode, market_codes=market_codes, refetch=refetch, today=today,
                           max_minutes=max_minutes)
        except JobAlreadyRunning as exc:
            if skip_if_running:
                self.stdout.write(f"Skipped: {exc} (the next scheduled run re-fetches the last {days} days)")
                return
            raise CommandError(str(exc))
        self.stdout.write(f"Run #{run.pk}: {run.status} | inserted {run.rows_inserted}, updated {run.rows_updated}, "
                          f"unchanged {run.rows_unchanged}, rejected {run.rows_rejected} | {run.parameters}")
        if run.error_summary:
            self.stdout.write(f"Error summary: {run.error_summary}")
        if run.status == "failed":
            raise CommandError("run failed - see IngestionRun in Django Admin")
