# Sprint Plan — Zariya MVP (18 days + 3-day buffer)

Day 1 = **Thu 2026-11-26**. Target MVP = **Day 18, Sun 2026-12-13**. Hard stop = **Day 21, Wed 2026-12-16**.
Days are calendar days. Progress and evidence live in [PROGRESS.md](PROGRESS.md).

## Timeline

```mermaid
gantt
    title Zariya MVP (Day 1 = 2026-11-26)
    dateFormat YYYY-MM-DD
    axisFormat %d %b
    section Foundation
    S0 Initialisation                 :s0, 2026-11-26, 1d
    S1 Source feasibility             :s1, 2026-11-27, 2d
    section Data
    S2 Data engineering + storage     :s2, 2026-11-28, 4d
    S3 EDA + analytics                :s3, 2026-12-01, 3d
    section ML
    S4 Forecasting experiments        :s4, 2026-12-03, 4d
    section App (parallel)
    S5 Django + FastAPI + React       :s5, 2026-12-01, 8d
    section GenAI
    S6 LangGraph + LangSmith          :s6, 2026-12-07, 4d
    section Ship
    S7 Integration, tests, deploy     :s7, 2026-12-11, 3d
    Buffer                            :buf, 2026-12-14, 3d
```

| Sprint | Days | Dates | Critical path? |
|---|---|---|---|
| S0 Initialisation | 1 | 26 Nov | yes |
| S1 Source feasibility | 2–3 | 27–28 Nov | **yes — everything data-driven depends on it** |
| S2 Data engineering & storage | 3–6 | 28 Nov–1 Dec | yes |
| S3 EDA & analytics | 6–8 | 1–3 Dec | yes |
| S4 Forecasting experiments | 8–11 | 3–6 Dec | yes |
| S5 Django, FastAPI, React (parallel) | 6–13 | 1–8 Dec | partially (integration) |
| S6 LangGraph & LangSmith | 12–15 | 7–10 Dec | yes (needs S4/S5 contracts) |
| S7 Integration, testing, deployment | 16–18 | 11–13 Dec | yes |
| Buffer | 19–21 | 14–16 Dec | only for P0 slippage |

**Critical path:** S1 verified source → S2 processed data in Postgres → S3 horizon decision → S4 selected
model + FastAPI endpoint → S6 real `get_forecast` tool → S7 Compose + deploy.

**Notebook round-trips** (you run, I review) are on the critical path. To limit waiting, notebooks are
delivered in batches and each batch is designed to run unattended in < 15 minutes where possible.

## Priorities

- **P0** (must): see [REQUIREMENTS.md](REQUIREMENTS.md) — verified source, backfill, ETL with provenance in
  Postgres, scheduled ingestion, freshness, EDA/analytics, baseline + statistical + XGBoost + executed
  LSTM/GRU, FastAPI inference, Django backend, React dashboard, LangGraph analyst on real tools, LangSmith
  config + eval set, PySpark notebook experiment (or documented blocker), Compose + tests + deploy attempt.
- **P1**: LSTM vs GRU, more commodities/markets, weather features, automated weekly retraining + promotion,
  prediction intervals, richer comparisons, CI.
- **P2**: production Spark, Spark cluster, TCN/N-HiTS/TFT, extensive RAG, anomaly detection, multi-agent, mobile.

P1/P2 work never starts while a P0 item on the critical path is open.

---

## Sprint 0 — Day 1 (Thu 26 Nov): Project initialisation

1. **Objective:** A clean, documented monorepo with agreed architecture, plan and acceptance criteria.
2. **Scope:** P0.
3. **Tasks:** inspect workspace/tools; create `Zariya/` monorepo; `git init`; write `CLAUDE.md`, README, docs,
   ADRs; `.gitignore`, `.gitattributes`, `.env.example`; environment checker; Sprint 0 checklist + tracker.
4. **Files:** root files, `docs/*`, `docs/decisions/*`, `scripts/check_env.py`, `data/README.md`,
   `artifacts/README.md`, directory skeleton (`.gitkeep`).
5. **Dependencies / parallel:** none.
6. **Expected outputs:** repository skeleton; environment report.
7. **Acceptance criteria:** directory tree exists; all required docs exist with real content; `check_env.py`
   runs with exit code 0; no secrets or data in Git; user has reviewed.
8. **Tests:** `python scripts/check_env.py`; `git status` shows only intended files.
9. **Manual steps (you):** review docs; decide the open questions in PROGRESS.md; start Docker Desktop.
10. **Effort / day:** ~1 day, Day 1.
11. **Risks / fallback:** none significant.

## Sprint 1 — Days 2–3 (27–28 Nov): Data source feasibility

> **Status 2026-11-27:** implemented; awaiting the user's full run of `01_source_audit.ipynb`. Outcome so far
> (ADR-0008, proposed): AMIS = primary wholesale source with history to 2008; PBS SPI = weekly retail incl.
> chicken (no backfill → no chicken forecast in the MVP); KP FMIS / Open-Meteo = P1; Qeemat Punjab = not usable.

1. **Objective:** Know — from evidence — which source(s) we can legally and technically use, with what
   history, frequency, fields and units; select the MVP source.
2. **Scope:** P0 (AMIS first, then PBS; Qeemat Punjab / KP FMIS as comparison; Open-Meteo for P1 weather).
3. **Tasks:**
   - Create the uv project environment (Python 3.12) with pinned notebook dependencies.
   - Implement minimal reusable helpers: polite HTTP client (User-Agent, delay, retries), raw-file writer
     (`.meta.json` + sha256), robots.txt check.
   - Inspect each source manually (I fetch pages from my environment where possible) and in
     `01_source_audit.ipynb`: page structure, data tables/downloads, date selectors, history depth, update
     frequency, units, price types, terms/robots.
   - Fetch a small real sample from the selected source into `data/raw`.
   - Fill in `DATA_SOURCES.md`; write ADR for the MVP source selection.
4. **Files:** `pyproject.toml`, `uv.lock`, `packages/zariya_common/{config,utilities}/…`,
   `pipelines/ingestion/http.py`, `pipelines/ingestion/raw_store.py`,
   `notebooks/data_engineering/01_source_audit.ipynb`, `docs/DATA_SOURCES.md`, `docs/decisions/ADR-0008-*`.
5. **Dependencies / parallel:** depends on S0. In parallel: draft Django models (not migrated) and frontend
   wireframes — no data-driven screens yet.
6. **Expected outputs:** source audit table with evidence; real raw sample + metadata; selected MVP source.
7. **Acceptance criteria:** every source has status *verified usable / usable with limits / not usable /
   blocked*, each backed by observed evidence (URL, date checked, sample); at least one P0-usable source **or**
   a documented official file import path; no access restriction bypassed.
8. **Tests:** unit tests for raw writer (immutability, hash) and HTTP client retry logic (mocked).
9. **Manual steps (you):** `uv sync`; run `01_source_audit.ipynb`; send back the executed notebook. If a
   source requires a manual download (e.g. an official Excel/PDF file), download it and place it in
   `data/raw/manual/<source>/`.
10. **Effort / day:** ~1.5 days, Days 2–3.
11. **Risks / fallback:** AMIS may lack bulk history or restrict automation → use date-by-date retrieval only if
    permitted and polite; otherwise official manual file imports (PBS releases) as the historical backbone
    and AMIS for incremental only; document the limitation. If *no* source permits automation, the MVP uses
    documented manual imports + scheduled reminder, and the plan is re-baselined with you.

## Sprint 2 — Days 3–6 (28 Nov–1 Dec): Data engineering & storage

1. **Objective:** A repeatable, idempotent Pandas ETL from source to PostgreSQL with provenance, validation,
   standardisation, freshness and logs; PySpark experiment run.
2. **Scope:** P0 (+ DE-14 revisions as P1).
3. **Tasks:** source adapter(s); parse → validate → standardise → dedup modules; alias/unit tables + seed
   fixtures; Docker Compose with PostgreSQL; minimal Django project with catalog/prices/ingestion models
   and migrations (pulled forward from S5 because loading goes through Django); `ingest` and `backfill`
   management commands; `IngestionRun` logging; freshness computation; notebooks 02–04 and 06; scheduler
   skeleton (APScheduler) for incremental runs.
4. **Files:** `pipelines/ingestion/adapters/<source>.py`, `pipelines/processing/{validate,standardize,dedup}.py`,
   `backend/django_core/…` (catalog, sources, prices, ingestion apps), `docker-compose.yml` (db service),
   `notebooks/data_engineering/02…04, 06`, tests under `pipelines/tests` and `backend/django_core/tests`,
   `docs/DATA_DICTIONARY.md` (final), `docs/PYSPARK_ETL_DECISION.md` (results).
5. **Dependencies / parallel:** needs S1 source decision. Parallel: React scaffold (S5) can start Day 6.
6. **Expected outputs:** processed dataset in Postgres + `data/processed/*.parquet`; data quality report;
   PySpark-vs-Pandas comparison.
7. **Acceptance criteria:** backfill loads real data; re-running ingestion adds 0 duplicate rows (proven by
   test and by notebook); invalid rows logged with reasons; every observation has source + raw file +
   fetch time; freshness status computed from verified thresholds; PySpark notebook executed with matching
   outputs **or** blocker documented with exact remediation.
8. **Tests:** adapter parse tests on saved raw fixtures; validation/standardisation unit tests; idempotency
   DB test; freshness threshold tests.
9. **Manual steps (you):** start Docker Desktop; `docker compose up -d db`; run migrations; run notebooks 02, 03,
   04, 06 and return them; (PySpark) confirm Java/winutils steps.
10. **Effort / day:** ~3.5 days, Days 3–6.
    **AMIS backfill plan (from the Sprint 1 audit):** ~20,700 city×date requests for 2008→today (~29 h at 5 s
    spacing, ~0.6 GB compressed raw). Run as a **resumable** background command, newest years first:
    phase A 2019-01-01→today (~8,700 requests, ~12 h, ideally overnight PKT), phase B 2008→2018 on later nights.
    Modelling can start on phase A data. Your PC must stay on and online during these runs.
11. **Risks / fallback:** messy/inconsistent units → keep original + flag unconvertible, don't guess; Windows
    Spark write issues → follow remediation in PYSPARK_ETL_DECISION.md, or run Spark in a Docker container;
    time-box PySpark to 0.5 day so it never blocks the Pandas pipeline.

## Sprint 3 — Days 6–8 (1–3 Dec): EDA & analytics foundation

1. **Objective:** Understand the real series and expose analytics through Django.
2. **Scope:** P0.
3. **Tasks:** notebook 05 (temporal features, trends, seasonality, gaps, irregular intervals, market/commodity
   behaviour); decide feasible forecast frequency and horizons; Django analytics service functions + endpoints
   (latest, history, aggregation, % change, moving averages, seasonality, comparisons).
4. **Files:** `notebooks/data_engineering/05_feature_engineering_and_eda.ipynb`, `notebooks/analytics/*`,
   `backend/django_core/apps/analytics/*`, `artifacts/figures/*`, `docs/ML_EXPERIMENTS.md` (data facts).
5. **Dependencies / parallel:** needs S2 data. Parallel: S5 frontend shell and Django catalog APIs.
6. **Expected outputs:** EDA figures + summary; documented horizon decision; analytics API.
7. **Acceptance criteria:** coverage/missingness per series quantified; horizon choice justified by data;
   analytics endpoints return values that match notebook computations on the same data.
8. **Tests:** analytics unit tests against hand-computed fixtures; API tests.
9. **Manual steps (you):** run notebook 05 and return it.
10. **Effort / day:** ~2 days, Days 6–8.
11. **Risks / fallback:** too little history for daily forecasting → aggregate to weekly series and/or fewer
    horizons; documented in ML_EXPERIMENTS.md.

## Sprint 4 — Days 8–11 (3–6 Dec): Forecasting experiments

1. **Objective:** Honest model comparison and a working inference endpoint.
2. **Scope:** P0: baselines, one statistical model, XGBoost, one executed LSTM or GRU. P1: LightGBM, LSTM vs
   GRU, intervals. P2: TCN/N-HiTS/TFT (notebooks 06–07 only if data supports; otherwise documented as skipped).
3. **Tasks:** ML notebooks 01–05, 08, 09; reusable `pipelines/forecasting` (splits, walk-forward, features,
   metrics, registry); model registry + promotion gate; FastAPI `/health`, `/v1/models`, `/v1/forecast`.
4. **Files:** `notebooks/machine_learning/01…09`, `pipelines/forecasting/*`, `backend/fastapi_ml/app/*`,
   `backend/fastapi_ml/tests/*`, `artifacts/models/*`, `artifacts/metrics/*`, `docs/ML_EXPERIMENTS.md`.
5. **Dependencies / parallel:** needs S3 horizon decision. Parallel: S5 Django/React continue.
6. **Expected outputs:** metrics table by model × horizon (from executed notebooks only); selected production
   model artifact + metadata; FastAPI serving it.
7. **Acceptance criteria:** no leakage (tests); every model compared to the seasonal-naive baseline; at least one
   DL model genuinely trained and evaluated; FastAPI returns schema-valid forecasts for the selected series;
   model failure returns a structured error, not a crash.
8. **Tests:** split/leakage tests; metric function tests; registry/promotion gate tests; FastAPI endpoint tests.
9. **Manual steps (you):** run ML notebooks (in batches) and return them; DL training runs on CPU.
10. **Effort / day:** ~3.5 days, Days 8–11.
11. **Risks / fallback:** DL underperforms baselines (likely with short series) → report honestly, keep the best
    model in production; CPU training slow → small networks, fewer epochs, global model across series.

## Sprint 5 — Days 6–13 (1–8 Dec, parallel): Django, FastAPI & React application

1. **Objective:** A working web application on real data and real forecast services.
2. **Scope:** P0 (Django admin used for Administration CRUD; React admin page shows status/summary).
3. **Tasks:** Django: custom user, DRF endpoints (catalog, prices, analytics, forecasts, freshness, ingestion
   runs, models), auth/permissions, admin, FastAPI client with timeout/fallback, `regenerate_forecasts`
   command, CORS/CSRF. React: Vite + TS + Tailwind scaffold, routing, API client, layout, 9 pages with
   loading/error/empty states, charts (Recharts), freshness badges, demo-data badge.
4. **Files:** `backend/django_core/**`, `frontend/**`, `packages/zariya_common/schemas/forecast.py`.
5. **Dependencies / parallel:** Django models from S2; analytics from S3; forecasts from S4. Frontend shell and
   static pages start Day 6; data screens wired as each API lands.
6. **Expected outputs:** app running locally against Postgres + FastAPI.
7. **Acceptance criteria:** every page renders real data (or an explicit empty/stale state); Django ↔ FastAPI
   works and degrades gracefully; React ↔ Django works; no fake live data.
8. **Tests:** DRF API integration tests; Django ↔ FastAPI client tests (mocked + live); Vitest component tests.
9. **Manual steps (you):** `npm install`; run dev servers; click through pages and report issues.
10. **Effort / day:** ~6 days spread over Days 6–13.
11. **Risks / fallback:** scope of 9 pages → reusable components, Django admin for CRUD; analytics/forecast API
    delays → build pages against the documented contracts, then switch to live.

## Sprint 6 — Days 12–15 (7–10 Dec): LangGraph & LangSmith

1. **Objective:** A data-grounded AI Market Analyst with tracing and evaluation.
2. **Scope:** P0; AI summaries P1; RAG P2.
3. **Tasks:** typed state, nodes (intake → entity extraction → routing → tool execution → evidence/freshness
   validation → grounded response → formatting); six tools over `ZariyaDataGateway`; Django assistant endpoint;
   React assistant page; LangSmith tracing config; evaluation dataset + evaluators; Urdu/English.
4. **Files:** `ai/**`, `backend/django_core/apps/assistant/*`, `frontend/src/pages/Assistant*`,
   `docs/LANGGRAPH_DESIGN.md`, `docs/LANGSMITH_EVALUATION.md`.
5. **Dependencies / parallel:** graph + tool schemas + fixture tests can start Day 10; real tools need S5 APIs
   and S4 forecasts.
6. **Expected outputs:** working assistant; evaluation results; trace link (when key provided).
7. **Acceptance criteria:** all numbers in answers come from tool outputs (eval check); stale/missing data
   disclosed; actual vs forecast distinguished; app runs with LangSmith disabled; a real LangSmith trace
   observed if credentials are supplied — otherwise recorded as "awaiting credentials".
8. **Tests:** node unit tests; graph tests with fixture gateway; evaluation run.
9. **Manual steps (you):** create a free **Groq** or **OpenRouter** API key and put it in `.env` (ADR-0007);
   LangSmith key optional later (none for now → tracing disabled, evaluators run locally).
10. **Effort / day:** ~3.5 days, Days 12–15.
11. **Risks / fallback:** no LLM key → graph verified with a deterministic stub LLM in tests, endpoint returns
    "assistant not configured"; LLM cost → rate limit + effort setting via env.

## Sprint 7 — Days 16–18 (11–13 Dec): Integration, testing, deployment

> **Moved after the MVP stop (owner, 2026-12-12).** Days 17–21 go to ADR-0015 (forecast every commodity that can be
> forecast honestly). Deployment starts after the owner's MVP review.

1. **Objective:** A tested, Dockerised MVP deployed (or a documented deployment blocker).
2. **Scope:** P0; CI is P1.
3. **Tasks:** Dockerfiles; full `docker-compose.yml` with health checks, volumes, logging; production settings;
   Caddy reverse proxy; scheduler container; end-to-end smoke tests (Playwright); backup/restore scripts;
   VPS deployment; docs.
4. **Files:** `deployment/docker/*`, `docker-compose.yml`, `docker-compose.prod.yml`, `deployment/scripts/*`,
   `Makefile` (Linux/VPS convenience), `tests/e2e/*`, `docs/DEPLOYMENT.md`, `docs/TESTING.md`.
5. **Dependencies / parallel:** all P0 features.
6. **Expected outputs:** `docker compose up` brings up a healthy stack; deployed URL.
7. **Acceptance criteria:** all test suites pass; health checks green; backup + restore drill done; deployment
   verified by actually loading the site — or blocker documented.
8. **Tests:** full test suite; E2E smoke; restore drill.
9. **Manual steps (you):** no VPS for now (owner, 2026-11-27) → Sprint 7 verifies a production-like **local**
   Docker Compose deployment plus a step-by-step VPS runbook; provide VPS access later if one becomes available.
10. **Effort / day:** ~3 days, Days 16–18.
11. **Risks / fallback:** no VPS access → verified local Compose deployment + exact VPS runbook; image too big
    for small VPS → CPU-only torch wheels, multi-stage builds.

## Buffer — Days 19–21 (14–16 Dec)

Reserved for notebook debugging, source access problems, data quality issues, integration bugs and
deployment issues. **No optional features until every P0 acceptance criterion is met.**

---

## Parallelisation rules

- Frontend scaffolding and Django core may start during the source audit; data screens use real contracts.
- FastAPI scaffolding may start while ML notebooks are prepared; no "production model available" claim before
  a model is actually trained and validated.
- LangGraph state, nodes, tool schemas and fixture tests may precede real endpoints.
- PySpark is time-boxed (≤ 0.5 day); a Java/Spark setup issue never blocks the Pandas pipeline.

## Top risks (full register in PROGRESS.md)

| # | Risk | Impact | Mitigation / fallback |
|---|---|---|---|
| R1 | Source has no usable history or restricts automation | Blocks P0 data | Manual official file imports; alternative source; re-baseline with you early (Day 3) |
| R2 | Short/irregular series | Weak DL, limited horizons | Weekly aggregation, global models, honest reporting |
| R3 | Inconsistent units/names/price types | Wrong analytics | Alias tables, keep originals, flag unconvertible, never merge price types |
| R4 | Notebook round-trip delays | Critical path slip | Batch notebooks, unattended runs, clear instructions |
| R5 | 7.4 GB RAM, no GPU, 24.8 GB free disk | Slow/failed local runs | Run services selectively, CPU-only torch, Spark driver 2g, prune Docker images |
| R6 | PySpark on Windows (winutils/Java) | Experiment blocked | Remediation steps; Docker-based Spark; time-box |
| R7 | No LangSmith key; free LLM tiers rate-limited; open models weaker at tool calling/Urdu | AI quality / remote tracing | Deterministic routing + number verification; stub LLM tests; "awaiting credentials" |
| R8 | No VPS access (confirmed) | Public deployment unverified | Local production-like Compose + VPS runbook |
| R10 | AMIS "All rights reserved", no reuse terms | Legal exposure at public launch | Polite collection + attribution; owner contacts AMIS before launch |
| R11 | AMIS backfill takes ~29 h of polite requests | Sprint 2 schedule | Resumable job, newest years first, overnight runs |
| R9 | Very new library versions (pandas 3, Vite 8, TS 7, Tailwind 4) | Integration friction | Pin versions, verify on install, fall back to previous minor if broken |
