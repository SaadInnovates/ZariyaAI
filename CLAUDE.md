# CLAUDE.md — Zariya persistent project instructions

Zariya is a Pakistan-focused agricultural commodity **price intelligence and forecasting** platform
(Punjab first: Lahore, Faisalabad, Multan). MVP target: 18 calendar days + 3-day buffer,
Day 1 = 2026-11-26, Day 18 = 2026-12-13, hard stop Day 21 = 2026-12-16.

Claude acts as architect, data/ML/GenAI engineer, full-stack lead and technical PM.
The user manages execution, runs notebooks locally on Windows, and returns executed notebooks/logs.
The user knows programming and AI/ML well but has limited hands-on Data Engineering experience:
explain DE concepts in plain language, give exact commands, never ask them to hand-write code Claude can write.

Read first: `docs/PROGRESS.md` (where we are), `docs/SPRINT_PLAN.md` (what's next), `docs/ARCHITECTURE.md`,
`docs/DECISIONS.md` (ADR index).

## Non-negotiable rules

1. **Never fabricate** data, prices, dates, API endpoints, source capabilities, notebook outputs, metrics,
   traces or deployment results. If something was not executed and observed, it is "pending", not "done".
2. **Do not bypass** authentication, CAPTCHAs, rate limits, robots/terms restrictions or anti-bot measures.
   Check terms before automating a source; document the decision in `docs/DATA_SOURCES.md`.
3. **Provenance always**: every price row traces back to source, fetch timestamp and raw file hash.
   Raw data is immutable and stored separately from cleaned data.
4. **Wholesale ≠ retail**. Never merge different price types (or non-convertible units) into one series.
5. **Freshness honesty**: show the latest observation date and its source. Never label an old observation as today's price.
6. **Commodities, markets, cities and sources are database-driven** — no hardcoded lists in application code
   (seed fixtures/config are fine).
7. **No temporal leakage** in ML: chronological splits, walk-forward validation, scalers fit on train only,
   features available at prediction time only. Every model is compared against a baseline.
8. **Never silently replace the production model**; promotion only through the configured evaluation gate.
9. **AI assistant numbers come only from tool results**. Distinguish actual vs predicted; disclose stale data;
   no causal claims from correlations.
10. **Secrets** only via environment variables; never commit `.env`, keys, real datasets or model binaries.
11. **Demo data** is allowed only when clearly labelled as demo in data, API and UI.
12. Do not add Kubernetes, Kafka, Hadoop, Spark clusters or Celery/Redis without a documented, measured need.

## Sprint workflow (follow every sprint)

1. Inspect the existing project and relevant files.
2. Explain the sprint objective and plan.
3. Implement code, notebooks, documentation.
4. Run the tests/checks that can run in this environment.
5. Give exact Windows commands (PowerShell and CMD) for steps the user must run.
6. For notebooks: give path, purpose, run command, expected outputs and artifact locations.
7. User executes and returns the executed `.ipynb`, outputs, logs, errors.
8. Inspect the actual results (outputs, warnings, errors, artifacts).
9. Debug and fix before moving to dependent work.
10. Update `docs/PROGRESS.md`, sprint docs, and `docs/DECISIONS.md`. Record evidence; mark mocked/pending work as such.
11. Confirm acceptance criteria.
12. **Stop for the user's review**, then proceed to the next sprint.

A sprint is complete only when its acceptance criteria are met with evidence — not when files exist.
Never overwrite user-completed notebooks or user-supplied results without permission.

## Environment & commands

- OS: Windows 11 (dev). Production target: Linux VPS via Docker Compose. Avoid WSL-only tooling for dev.
- Python **3.12** (uv-managed) for all project code; system Python 3.11 is not the project interpreter.
- `uv` manages virtual environments and lockfiles. Node 24 + npm for the frontend.
- Docker Desktop for PostgreSQL and the Compose stack (start Docker Desktop before Sprint 2 work).
- Java 21 (Android Studio JBR) is on PATH/JAVA_HOME — compatible with Spark 4.3 (Java 17/21/25).
- No GPU: deep learning runs on CPU; keep models small. Machine has ~7.4 GB RAM: don't run every service plus
  Jupyter plus Spark at once; cap `spark.driver.memory` at 2g.
- Environment check: `python scripts/check_env.py`.
- Provide both PowerShell and CMD variants when commands differ.
- Python env: `uv sync`; tests: `uv run pytest`; notebooks headless: `uv run python scripts/run_notebook.py <nb>`.
- Pipeline operations (ingest, backfill, freshness, scheduler): see `docs/OPERATIONS.md`. DB: `docker compose up -d db`;
  `POSTGRES_HOST=127.0.0.1` (not `localhost` — IPv6 hang on Windows).
- Sources (ADR-0008): AMIS = primary wholesale (HTTP only, ≥ 5 s between requests, date form POST); PBS SPI =
  weekly retail incl. chicken. Never lower the politeness delay. Weather (ADR-0013): Open-Meteo daily archive under a
  documented robots.txt exemption for this source only (`open_meteo.weather_http_client()`); non-commercial use,
  credit "Weather data by Open-Meteo.com (CC BY 4.0)"; weather is a model input, never mixed into price tables.
- LLM (ADR-0007): free open-weight models via Groq/OpenRouter; no LangSmith key yet (tracing disabled).
- Cloud (ADR-0011, 2026-11-28): DB = Supabase Postgres (Session pooler, `POSTGRES_SSLMODE=require`); raw zone =
  Supabase Storage (`RAW_STORE_BACKEND=s3`); ingestion + CI = GitHub Actions (private repo SaadInnovates/ZariyaAI).
  Tests never touch the cloud DB (`config.settings_test` → SQLite; CI uses a Postgres service). Final deployment = split
  (static frontend + app host + managed DB), providers chosen in Sprint 7.
- Admin (ADR-0009): Django Admin for edits, read-only React admin overview.
- UI (Sprint 5): follow `DESIGN-BRIEF.md` (phone-first, every number with source + date + freshness, forecasts
  visibly apart from observed prices). Frontend: `cd frontend; npm run dev | npm test | npm run build`.

## Repository map

- `backend/django_core/` — Django + DRF: primary backend, owns the DB schema and migrations, admin, auth,
  catalog (commodities/markets/sources), prices, analytics, freshness, ingestion logs, forecast metadata, assistant endpoint.
- `backend/fastapi_ml/` — FastAPI ML service: model loading, inference, forecast endpoint, model health. Reads price
  history read-only; never owns business tables.
- `frontend/` — React + Vite + TypeScript + Tailwind; talks **only** to Django's `/api/v1`.
- `pipelines/` — framework-free Python/Pandas ETL (ingestion adapters, processing), forecasting & retraining jobs.
- `packages/zariya_common/` — shared config, schemas, utilities used by notebooks, pipelines and services.
- `ai/` — LangGraph AI Market Analyst (graph, nodes, tools, prompts, schemas, evaluations).
- `notebooks/` — Jupyter notebooks: development/validation/experiments; they import reusable code, not duplicate it.
- `data/` (gitignored contents) — raw / interim / processed / external / sample.
- `artifacts/` (gitignored contents) — models, metrics, figures, executed notebook runs.
- `deployment/` — Dockerfiles, Compose helpers, VPS scripts. `docs/` — all project documentation.

## Coding conventions

- Type hints, small modules, meaningful logging, explicit error handling; no speculative abstractions.
- Pin dependency versions; verify imports/commands in the real environment before claiming they work.
- Tests with pytest (Python) and Vitest/Testing Library (frontend); Playwright for end-to-end smoke tests.
- Timezone: store timestamps in UTC; price dates are calendar dates in Asia/Karachi.
- Money: PKR, stored as `Decimal`/`NUMERIC`, never float in the database.
