"""Print freshness per source and per series.

Usage (repo root):  uv run python backend/django_core/manage.py freshness_report [--series]
"""

from django.core.management.base import BaseCommand

from apps.sources.freshness_service import series_freshness, source_freshness
from apps.sources.models import DataSource


class Command(BaseCommand):
    help = "Show Fresh / Delayed / Stale / Source unavailable status per source (and per series with --series)."

    def add_arguments(self, parser):
        parser.add_argument("--series", action="store_true")

    def handle(self, *args, series, **opts):
        for s in DataSource.objects.filter(is_active=True):
            f = source_freshness(s)
            self.stdout.write(f"{s.code:12} {f.status:18} latest={f.latest_observation_date} age_days={f.age_days} "
                              f"(delayed>={s.delayed_after_days}d, stale>={s.stale_after_days}d)")
        if series:
            self.stdout.write("")
            for r in series_freshness():
                self.stdout.write(f"{r['source']:6} {r['commodity']:22} {r['market']:20} {r['price_type']:10} "
                                  f"{r['status']:10} latest={r['latest_observation_date']} age={r['age_days']}")
