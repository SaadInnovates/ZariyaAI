# ADR-0016 — Deployment: Vercel (frontend + Django API), Supabase, forecasts by a weekly GitHub Actions job

- **Status:** Accepted (owner 2026-12-13); implementation in progress, first deploy pending · **Date:** 2026-12-13
- **Related:** ADR-0011 (split deployment; its 2026-12-02 revision is superseded here), ADR-0004 (scheduler),
  ADR-0012/0015 (forecast serving), CLAUDE.md rules 5, 8, 10.

## Context
ADR-0011 chose a split deployment and left the providers to Sprint 7. Its 2026-12-02 revision planned all
background jobs on an always-on app server. The owner proposed (2026-12-13) Vercel for the frontend and Django,
Supabase for the database, and Hugging Face ZeroGPU for the ML ensemble. Checks made before deciding:
- **ZeroGPU** works only with Gradio SDK Spaces, not Docker/FastAPI, and mostly needs a PRO subscription
  (HF docs, 2026-12-13). The ensemble does not need a GPU: forecasts are made once a week and stored in the DB;
  pages only read stored forecasts (ARCHITECTURE §5.3).
- **Vercel Python functions:** 500 MB uncompressed bundle, Hobby max duration 300 s, 2 GB memory, no tree-shaking,
  Django served as one WSGI function. "Services" (frontend + backend on one domain) are Beta on all plans.
- The repository is public (checked 2026-12-13: no secrets or datasets in files or history), so GitHub Actions
  minutes are free and runners are larger.

## Decision
| Part | Platform |
|---|---|
| React frontend | Vercel service `web` (`frontend/`, Vite build, SPA fallback) |
| Django API + assistant + admin | Vercel service `api` (`vercel_app.py`, WSGI), same domain: `/api/*`, `/admin/*` |
| Database + raw files | Supabase (Postgres via the **transaction pooler**, port 6543; Storage bucket) |
| ML ensemble (weekly forecasts) | GitHub Actions `forecast-weekly.yml`: `scripts/publish_model.py` on a CPU runner |
| Data collection | GitHub Actions + Supabase `pg_cron` dispatcher (unchanged from development) |
| End-to-end tests | Playwright against the deployed URL |

Consequences in code (2026-12-13):
1. `pyproject.toml`: ingestion-only packages (`apscheduler`, `beautifulsoup4`, `lxml`, `openpyxl`, `pyarrow`) move to a
   new `ingest` group (default group locally; every workflow syncs `--group ingest`). Measured Linux install of the
   remaining main dependencies: **408 MB** (was 587 MB, over the limit).
2. Linux installs CPU-only `torch` from the PyTorch CPU index (no ~2.5 GB of NVIDIA libraries on runners).
3. Settings: `POSTGRES_POOL_MODE=transaction` turns off prepared statements and server-side cursors;
   `DJANGO_BEHIND_PROXY` trusts `X-Forwarded-Proto`; WhiteNoise serves admin files from `DJANGO_STATIC_URL`
   (`/api/static/` on Vercel); `FASTAPI_ML_BASE_URL` empty = no ML service next to the app, and `/health` reports
   `ml_service.status = "not_deployed"` (not an outage).
4. There is no always-on process, so `run_scheduler` is not used in production; each scheduled job runs in exactly
   one place (GitHub Actions / Supabase cron). Forecasts are regenerated every Thursday 09:00 PKT, after the AMIS
   week (W-WED) closes. The production model is still only the one promoted by the gate (rule 8).

## Consequences
- No server to maintain or pay for; everything is on free tiers.
- Serverless memory is not kept between requests: the market report cache (LocMem) may rebuild on a cold start
  (~30 s measured locally on a first load). Within the 300 s limit; precomputing it is a later improvement.
- Vercel Services is Beta. Fallback if it misbehaves: two Vercel projects (frontend, API) with CORS/CSRF set for the
  frontend domain.
- If the repository is inactive for 60 days GitHub disables scheduled workflows; re-enable them or push a commit.

## Revision — 2026-12-13 (cold start)
Measured live on 2026-12-13: the first API request after idle took 15.3 s (`/health`) and 18.7 s (`/dashboard/`);
warm requests took about 4–5 s. `X-Vercel-Id` showed the function in `iad1` (US East), while the Supabase pooler is
in `ap-southeast-2` (Sydney), so every query crossed the Pacific. Django's local start-up was 8.5 s, of which the
assistant's LangChain/LangGraph imports were about 3.3 s.
1. The API function is pinned to `syd1`, next to the database (`vercel.json`, `services.api.functions.regions`;
   Hobby allows one region of choice).
2. The assistant is imported on its first request, not at Django start-up (`apps/assistant/views.py`); local start-up
   fell to about 3.9 s with the assistant API tests passing (11/11).
Effect on the live site (deployed 2026-12-13, `main` `3476b01`): the function now runs in `syd1`
(`X-Vercel-Id: bom1::syd1`); `/health` 1.15–1.45 s and `/dashboard/` 0.69–1.94 s, against 15–19 s first and 4–5 s warm
before. A first request after a long idle is still to be measured. Page HTML and static files are
still served from Vercel's global edge; only API calls run in Sydney. The point is to sit next to the database: one
long hop per request instead of one per query.
