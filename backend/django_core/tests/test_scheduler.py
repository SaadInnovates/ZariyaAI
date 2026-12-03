from django.core.management import call_command
from django.core.management.base import CommandError
import pytest

from apps.ingestion import scheduler as sched


def test_jobs_built_from_env(monkeypatch):
    monkeypatch.setenv("SCHEDULE_INGESTION_CRON", "15 20 * * *")
    s = sched.build_scheduler()
    jobs = {j.id: j for j in s.get_jobs()}
    assert set(jobs) == {"amis_incremental_evening", "amis_incremental_morning", "pbs_weekly", "weather_daily",
                         "forecasts_daily"}
    assert "hour='20'" in str(jobs["amis_incremental_evening"].trigger)
    assert jobs["pbs_weekly"].max_instances == 1


def test_job_errors_do_not_crash_scheduler(monkeypatch):
    def boom(*a, **k):
        raise RuntimeError("source down")
    monkeypatch.setattr(sched, "call_command", boom)
    monkeypatch.setattr(sched, "close_old_connections", lambda: None)  # no DB in this unit test
    sched.run_command("x", "ingest_amis", {})  # must not raise


def test_refuses_to_start_unless_enabled(monkeypatch, capsys):
    monkeypatch.setenv("SCHEDULER_ENABLED", "false")
    call_command("run_scheduler", "--list")  # listing is always allowed
    assert "amis_incremental_evening" in capsys.readouterr().out
    with pytest.raises(CommandError):
        call_command("run_scheduler")
