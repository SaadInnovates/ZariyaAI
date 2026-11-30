"""Load commodities from AMIS pages already in the raw zone (no requests to AMIS).

    python manage.py reprocess_amis --commodities brinjal,spinach      # explicit list
    python manage.py reprocess_amis --without-data                     # every active commodity with no AMIS rows yet
    python manage.py reprocess_amis --without-data --max-minutes 330   # time budget; re-run resumes
"""

from django.core.management.base import BaseCommand, CommandError

from apps.catalog.models import Commodity
from apps.ingestion.models import IngestionRun
from apps.ingestion.jobs import JobAlreadyRunning, run_amis_reprocess


class Command(BaseCommand):
    help = "Re-parse stored AMIS pages and load the given commodities (idempotent, resumable)."

    def add_arguments(self, parser):
        parser.add_argument("--commodities", help="comma-separated commodity codes")
        parser.add_argument("--without-data", action="store_true",
                            help="all active commodities with an AMIS alias and no AMIS observations yet")
        parser.add_argument("--max-minutes", type=float)
        parser.add_argument("--workers", type=int, default=8)
        parser.add_argument("--skip-if-running", action="store_true")

    def handle(self, *args, **opts):
        if opts["commodities"]:
            codes = [c.strip() for c in opts["commodities"].split(",") if c.strip()]
        elif opts["without_data"] and (unfinished := IngestionRun.objects.filter(job_name="ingest_amis_reprocess")
                                       .order_by("-started_at").first()) and unfinished.status != IngestionRun.Status.SUCCESS:
            codes = unfinished.parameters["commodities"]          # resume the same set where it stopped
            self.stdout.write(f"resuming unfinished run #{unfinished.id}")
        elif opts["without_data"]:
            codes = list(Commodity.objects.filter(is_active=True, aliases__source__code="amis")
                         .exclude(observations__source__code="amis").distinct().order_by("code")
                         .values_list("code", flat=True))
            if not codes:
                self.stdout.write("nothing to do: every active AMIS commodity already has data")
                return
        else:
            raise CommandError("give --commodities or --without-data")
        self.stdout.write(f"reprocessing {len(codes)} commodities: {', '.join(codes)}")
        try:
            run = run_amis_reprocess(commodity_codes=codes, max_minutes=opts["max_minutes"], workers=opts["workers"])
        except JobAlreadyRunning as exc:
            if opts["skip_if_running"]:
                self.stdout.write(f"skipped: {exc}")
                return
            raise CommandError(str(exc)) from exc
        p = run.parameters
        self.stdout.write(f"run #{run.id} {run.status}: pages {p.get('pages')} (failed {p.get('pages_failed')}, "
                          f"empty {p.get('pages_empty')}) | inserted {run.rows_inserted} updated {run.rows_updated} "
                          f"unchanged {run.rows_unchanged} rejected {run.rows_rejected} | last raw fetch id "
                          f"{p.get('last_raw_fetch_id')} {run.error_summary}")
