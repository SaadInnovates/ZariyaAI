"""Run the Zariya job scheduler in the foreground (Ctrl+C to stop).

Usage (repo root):  uv run python backend/django_core/manage.py run_scheduler [--list]
Requires SCHEDULER_ENABLED=true in .env (a safety switch so it is never started by accident).
In production it runs in its own `scheduler` container (Sprint 7).
"""

import os
from datetime import datetime
from zoneinfo import ZoneInfo

from django.core.management.base import BaseCommand, CommandError

from apps.ingestion.scheduler import TZ, build_scheduler


class Command(BaseCommand):
    help = "Run the APScheduler-based job scheduler (ingestion jobs on cron schedules)."

    def add_arguments(self, parser):
        parser.add_argument("--list", action="store_true", help="only print the schedule and exit")

    def handle(self, *args, list, **opts):
        scheduler = build_scheduler()
        now = datetime.now(ZoneInfo(TZ))
        for job in scheduler.get_jobs():
            nxt = job.trigger.get_next_fire_time(None, now)
            self.stdout.write(f"{job.id:28} next run: {nxt:%Y-%m-%d %H:%M %Z}   trigger: {job.trigger}")
        if list:
            return
        if os.environ.get("SCHEDULER_ENABLED", "false").lower() not in ("1", "true", "yes"):
            raise CommandError("SCHEDULER_ENABLED is not true in .env - refusing to start")
        self.stdout.write("Scheduler running. Ctrl+C to stop.")
        try:
            scheduler.start()
        except (KeyboardInterrupt, SystemExit):
            self.stdout.write("Scheduler stopped.")
