# ADR-0004 — Scheduler: APScheduler in a dedicated container

- **Status:** Proposed (confirm in Sprint 2 once source cadence is known) · **Date:** 2026-11-26

## Context
Jobs: ingestion, ETL/validation, forecast regeneration (daily), candidate retraining (weekly, P1), monitoring.
Volumes are small and jobs run a few times per day at most. Jobs need logs, retries and an inspectable status.
Development is on Windows (no cron); production is a Linux VPS.

## Decision
- An **APScheduler** process (`scheduler` service, Django image) triggers Django management commands using cron
  expressions from env vars (`SCHEDULE_*_CRON`, Asia/Karachi time zone).
- Every job writes a `JobRun` record: name, start/end, status, attempts, error summary, counts.
- Network/source failures retry with exponential backoff (bounded); validation failures do not retry.
- A guard prevents overlapping runs of the same job (DB advisory lock or `JobRun` "running" check).
- Jobs are also runnable manually: `python manage.py ingest --source <code>`, etc.

## Consequences
- One extra lightweight container; no broker.
- If we later need distributed workers or high throughput, migrate to Celery + Redis (commands stay the same).

## Alternatives considered
- Celery + Redis: more moving parts than the workload justifies.
- Host cron on the VPS: simple in production but not portable to Windows dev and harder to inspect from the app.
