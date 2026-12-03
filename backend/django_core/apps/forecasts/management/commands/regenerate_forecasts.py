"""Ask the FastAPI ML service for a forecast of every in-scope series and store the results.

    uv run python backend/django_core/manage.py regenerate_forecasts [--skip-if-running]

Never fails because of ML problems: an unreachable service or a missing production model is recorded on the
ForecastRun (status=failed) and the last good forecasts stay served (ARCHITECTURE §5.3).
"""

from django.core.management.base import BaseCommand

from apps.forecasts.services import regenerate_forecasts
from apps.ingestion.jobs import JobAlreadyRunning, job_lock


class Command(BaseCommand):
    help = "Regenerate stored forecasts through the ML service."

    def add_arguments(self, parser):
        parser.add_argument("--skip-if-running", action="store_true",
                            help="exit quietly if another regenerate_forecasts holds the lock")

    def handle(self, *args, skip_if_running, **opts):
        try:
            with job_lock("regenerate_forecasts"):
                run = regenerate_forecasts()
        except JobAlreadyRunning:
            if skip_if_running:
                self.stdout.write("regenerate_forecasts is already running - skipped")
                return
            raise
        self.stdout.write(f"run={run.pk} status={run.status} served={run.n_served} "
                          f"unavailable={run.n_unavailable} failed={run.n_failed}")
        if run.error_summary:
            self.stdout.write(run.error_summary.splitlines()[0])
