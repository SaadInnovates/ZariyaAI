"""Write the ML dataset snapshot (weekly panel + weather + gate status + manifest) for the forecasting notebooks.

Usage (repo root):
    uv run python backend/django_core/manage.py export_ml_dataset                 # -> data/ml_snapshots/<id>/
    uv run python backend/django_core/manage.py export_ml_dataset --as-of 2026-12-03
In GitHub Actions (`ml-dataset.yml`) the folder is then packed into the PRIVATE bucket for Colab.
"""

from datetime import date
from pathlib import Path

from django.core.management.base import BaseCommand, CommandError

from apps.forecasts.snapshot import build_snapshot
from zariya_common.config.settings import get_settings
from zariya_common.utilities.timeutils import today_pkt


class Command(BaseCommand):
    help = "Export the ML dataset snapshot used by notebooks/machine_learning (Colab)."

    def add_arguments(self, parser):
        parser.add_argument("--as-of", type=date.fromisoformat, help="snapshot date (default: today, PKT)")
        parser.add_argument("--out", type=Path, help="parent folder (default: data/ml_snapshots)")

    def handle(self, *args, as_of, out, **opts):
        out = out or get_settings().data_dir / "ml_snapshots"
        try:
            path = build_snapshot(out, as_of or today_pkt())
        except ValueError as exc:
            raise CommandError(str(exc)) from exc
        self.stdout.write(f"snapshot written: {path}")
        self.stdout.write(f"SNAPSHOT_ID={path.name}")
