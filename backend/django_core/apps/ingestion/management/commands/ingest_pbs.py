"""Ingest the latest PBS weekly SPI annex (retail prices).

Usage (repo root):  uv run python backend/django_core/manage.py ingest_pbs
Only the latest week is published on the PBS page, so this should run weekly; history accumulates from now on.
"""

from django.core.management.base import BaseCommand, CommandError

from apps.ingestion.jobs import JobAlreadyRunning, run_pbs


class Command(BaseCommand):
    help = "Ingest the latest PBS weekly SPI Appendix-A (retail prices)."

    def handle(self, *args, **opts):
        try:
            run = run_pbs()
        except JobAlreadyRunning as exc:
            raise CommandError(str(exc))
        self.stdout.write(f"Run #{run.pk}: {run.status} | inserted {run.rows_inserted}, updated {run.rows_updated}, "
                          f"unchanged {run.rows_unchanged}, rejected {run.rows_rejected}")
        if run.error_summary:
            self.stdout.write(f"Error summary: {run.error_summary}")
        if run.status == "failed":
            raise CommandError("run failed - see IngestionRun in Django Admin")
