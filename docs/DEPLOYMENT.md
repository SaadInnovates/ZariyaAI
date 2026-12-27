# Deployment

Status: **Sprint 7 in progress — configuration written and tested locally; first deploy pending.** Decision:
ADR-0016 (2026-12-13). The single-VPS Docker Compose plan further down is kept only as a fallback reference.

## A. Production layout (ADR-0016)

| Part | Where | Config |
|---|---|---|
| Frontend (React) | Vercel service `web` | `vercel.json` → `frontend/`, `npm run build`, `dist`, SPA fallback |
| Django API, assistant, admin | Vercel service `api` (one Python function) | `vercel_app.py`; routes `/api/*`, `/admin/*` |
| Database, raw files | Supabase Postgres (transaction pooler) + Storage | env vars below |
| Weekly forecasts (ML ensemble) | GitHub Actions `forecast-weekly.yml`, Thursday 09:00 PKT | repo secrets |
| Data collection | GitHub Actions (`ingest-daily.yml`, …) + Supabase `pg_cron` dispatcher | unchanged |

The frontend calls `/api/v1` on its own domain, so no CORS setting is needed.

## B. One-time setup (owner)

1. Vercel: sign up with GitHub → **Add New… → Project** → import the repository → keep the root directory as the
   repository root (Vercel reads `vercel.json`).
2. Vercel → Project → **Settings → Environment Variables** (Production), add:

| Name | Value |
|---|---|
| `ZARIYA_ENV` | `production` |
| `DJANGO_DEBUG` | `false` |
| `DJANGO_SECRET_KEY` | a new long random value (not the one in your local `.env`) |
| `DJANGO_ALLOWED_HOSTS` | `<your-project>.vercel.app` |
| `DJANGO_CSRF_TRUSTED_ORIGINS` | `https://<your-project>.vercel.app` |
| `DJANGO_BEHIND_PROXY` | `true` |
| `DJANGO_STATIC_URL` | `/api/static/` |
| `POSTGRES_HOST` | same pooler host as in `.env` |
| `POSTGRES_PORT` | `6543` (transaction pooler) |
| `POSTGRES_POOL_MODE` | `transaction` |
| `POSTGRES_DB`, `POSTGRES_USER`, `POSTGRES_PASSWORD` | same as in `.env` |
| `POSTGRES_SSLMODE` | `require` |
| `FASTAPI_ML_BASE_URL` | empty (no ML service on Vercel) |
| `LLM_PROVIDER`, `LLM_MODEL`, `GROQ_API_KEYS` | same as in `.env` |
| `GEMINI_API_KEY`, `GEMINI_MODEL`, `COHERE_API_KEY`, `COHERE_MODEL` | same as in `.env` (optional fallbacks when Groq fails; Cohere only with a production key, trial keys are not allowed in production) |
| `LANGSMITH_TRACING`, `LANGSMITH_API_KEY`, `LANGSMITH_PROJECT` | same as in `.env` (optional) |

3. GitHub → repository → **Settings → Secrets and variables → Actions**: the ingestion secrets already exist
   (`DJANGO_SECRET_KEY`, `POSTGRES_*`, `RAW_S3_*`); `forecast-weekly.yml` uses the same ones.
4. Deploy, then run **Actions → Forecast - weekly regeneration → Run workflow** once.

## C. Verification (record results in PROGRESS)
- `/api/v1/health/`: `database = ok`, `ml_service.status = not_deployed`, last forecast run listed.
- Pages load with real data on phone and desktop; `/admin/` shows styled login.
- Playwright smoke test against the deployed URL (`TESTING.md`).
- Weekly job: duration, served/unavailable/failed counts.

## D. Limits to remember
- Python packages: `pyproject.toml` keeps only `dev` as a default group. Vercel installs with `uv sync --no-dev`; with
  more default groups the bundle passed 500 MB, Vercel switched to "large function" mode (packages installed into
  `/tmp` at every cold start) and the function crashed with "No space left on device" (2026-12-13).
  `UV_NO_DEFAULT_GROUPS` set in Vercel did not prevent it.
- Vercel Hobby: 300 s per request, 2 GB memory, 500 MB Python bundle (measured 408 MB of packages on Linux).
- Serverless: in-memory caches can be lost between requests; a cold market report takes ~30 s.
- GitHub disables scheduled workflows after 60 days without repository activity.

---

# Fallback reference: single VPS with Docker Compose (not used)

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
