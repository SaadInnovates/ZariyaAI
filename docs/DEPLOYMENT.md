# Deployment Plan

Status: **Plan. Nothing is deployed.** ⚠️ **Superseded in direction by ADR-0011 (2026-11-28):** the owner chose a split
deployment (static frontend + app host + managed PostgreSQL) with GitHub Actions for daily data collection. The
single-VPS Docker Compose design below remains the local/production-like reference and a fallback.

## 1. Target

A single **budget Linux VPS** running Docker Compose. Suggested minimum: 2 vCPU, 4 GB RAM (+ swap),
40 GB SSD, Ubuntu LTS. Training heavier models may need 8 GB, or training can run on the dev machine with
artifacts uploaded. Check current prices with the provider when choosing; no paid managed services are
required.

## 2. Services (Docker Compose)

| Service | Image | Purpose | Health check |
|---|---|---|---|
| `proxy` | Caddy | TLS (automatic certificates when a domain is set), serves the built frontend, proxies `/api` and `/admin` | HTTP 200 on `/` |
| `django` | project image (Python 3.12) | gunicorn + Django/DRF | `/api/v1/health/` |
| `fastapi-ml` | project ML image (CPU torch) | uvicorn inference, internal only | `/health` |
| `db` | PostgreSQL (major version pinned in Sprint 2) | Database | `pg_isready` |
| `scheduler` | Django image | APScheduler: ingestion, forecast regeneration, monitoring | `JobRun` heartbeat |
| `trainer` (P1) | ML image | Weekly candidate retraining | job status |

Volumes: `pgdata` (database), `raw_data` (`data/raw`), `artifacts` (models, metrics), `caddy_data`.
Only `proxy` publishes ports (80/443). FastAPI and Postgres stay on the internal network.

## 3. Configuration & secrets

- Production `.env` lives only on the server (`chmod 600`), never in Git; `.env.example` documents every key.
- Distinct strong values for `DJANGO_SECRET_KEY`, DB passwords, `FASTAPI_ML_INTERNAL_TOKEN`.
- `DJANGO_DEBUG=false`, strict `ALLOWED_HOSTS`, secure cookies, HSTS via Caddy.
- FastAPI uses the read-only DB role.

## 4. Deployment steps (outline — exact commands verified in Sprint 7)

1. Provision VPS; create a non-root sudo user; SSH keys only; enable firewall (allow 22, 80, 443).
2. Install Docker Engine + Compose plugin.
3. Copy/clone the repo; create `.env`; copy the production model artifact(s) to the `artifacts` volume.
4. `docker compose -f docker-compose.yml -f docker-compose.prod.yml up -d --build`
5. Run migrations and seed catalog fixtures; create a superuser.
6. Run an initial backfill/ingestion; regenerate forecasts.
7. Verify: health checks, pages load with real data, scheduler runs, logs clean. Record evidence.

## 5. Backups & restore

- **Database:** nightly `pg_dump` (custom format) via a scheduled job; keep 7 daily + 4 weekly; copy off-server
  (e.g. to your machine or low-cost object storage).
- **Raw data:** `data/raw` is the provenance archive — include it in off-server backups (compressed, incremental).
- **Models:** `artifacts/models` production versions backed up with their metadata.
- **Restore drill** (Sprint 7, required): restore the latest dump into a fresh database and run smoke tests.

## 6. Logging & monitoring

- Container logs to stdout with Docker `json-file` rotation (size + count limits).
- Data Health page: freshness, ingestion runs, errors, production model version.
- Optional (P1): uptime check from an external free monitor; LangSmith for assistant traces.

## 7. Updates

Pull → build → `up -d` → migrate → smoke test; keep the previous image tag for rollback; back up the DB before
migrations.

## 8. Fallback

If VPS access is not available by Day 16, deliver a verified local Docker Compose deployment plus this runbook,
and record deployment as "blocked: no infrastructure access".
