"""Job schedule (ADR-0004): APScheduler running Django management commands on cron expressions.

Cron expressions come from environment variables (Asia/Karachi time). Every job:
- runs at most once at a time (max_instances=1) and skips if the job's DB lock is held
  (e.g. a long backfill is running);
- catches and logs errors so the scheduler keeps running; the job's own IngestionRun row
  records the outcome for the Data Health page.
"""

from __future__ import annotations

import logging
import os

from apscheduler.schedulers.blocking import BlockingScheduler
from apscheduler.triggers.cron import CronTrigger
from django.core.management import call_command
from django.core.management.base import CommandError
from django.db import close_old_connections

log = logging.getLogger("zariya.scheduler")
TZ = os.environ.get("ZARIYA_TIMEZONE", "Asia/Karachi")

# name -> (env var, default cron, command, kwargs)
JOBS: dict[str, tuple[str, str, str, dict]] = {
    # AMIS rates arrive during the day: one evening run + one next-morning run to catch late entries
    "amis_incremental_evening": ("SCHEDULE_INGESTION_CRON", "0 19 * * *", "ingest_amis", {"mode": "incremental", "days": 3}),
    "amis_incremental_morning": ("SCHEDULE_INGESTION_MORNING_CRON", "30 7 * * *", "ingest_amis", {"mode": "incremental", "days": 3}),
    # PBS publishes the weekly SPI on Fridays (file Last-Modified Fri morning UTC); run Friday + Saturday evenings
    "pbs_weekly": ("SCHEDULE_PBS_CRON", "0 18 * * fri,sat", "ingest_pbs", {}),
    # Open-Meteo weather (ADR-0013): re-check the last 14 days once a day
    "weather_daily": ("SCHEDULE_WEATHER_CRON", "15 19 * * *", "ingest_weather", {"mode": "incremental", "days": 14}),
    # Forecasts (ARCHITECTURE §5.3): after the evening AMIS + weather runs; needs the ML service running
    "forecasts_daily": ("SCHEDULE_FORECASTS_CRON", "0 20 * * *", "regenerate_forecasts", {"skip_if_running": True}),
}


def run_command(name: str, command: str, kwargs: dict) -> None:
    close_old_connections()
    log.info("job %s starting: %s %s", name, command, kwargs)
    try:
        call_command(command, **kwargs)
        log.info("job %s finished", name)
    except CommandError as exc:
        log.warning("job %s ended with: %s", name, exc)
    except Exception:  # keep the scheduler alive; the IngestionRun row holds details
        log.exception("job %s crashed", name)
    finally:
        close_old_connections()


def build_scheduler() -> BlockingScheduler:
    scheduler = BlockingScheduler(timezone=TZ)
    for name, (env_var, default_cron, command, kwargs) in JOBS.items():
        cron = os.environ.get(env_var, default_cron)
        scheduler.add_job(run_command, CronTrigger.from_crontab(cron, timezone=TZ), args=[name, command, kwargs],
                          id=name, name=name, max_instances=1, coalesce=True, misfire_grace_time=3600,
                          replace_existing=True)
    return scheduler
