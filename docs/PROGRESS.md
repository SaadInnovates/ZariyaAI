# Progress — Zariya MVP

Legend: ✅ done (with evidence) · 🟡 in progress · ⏳ pending · 🧪 mocked/fixture only · ⛔ blocked · ➖ skipped (documented)

Last updated: **2026-12-02 (Day 7)** — Sprint 2 ✅ **approved by owner 2026-11-30**; Sprint 3 (EDA & analytics) ✅ **approved by owner 2026-12-02** (ADR-0012 §8 revised: all 3 cities in scope). **Sprint 4 started** (branch `sprint-4`): weather ingestion (ADR-0013) built and tested; cloud load ⏳ pending. 34 Tier A commodities: reprocess 🟡 **partial** (2025-01-22 → today loaded; older history pending, see Sprint 3 #10).

## Delivery tracker (18 + 3 days)

| Day | Date | Planned | Status | Notes |
|---|---|---|---|---|
| 1 | Thu 26 Nov | S0 Initialisation | ✅ | Approved by owner 2026-11-27 |
| 2 | Fri 27 Nov | S1 Source feasibility | ✅ | Full audit run verified; S2 groundwork (processing, Django core, compose) done in parallel |
| 3 | Sat 28 Nov | S1 → S2 start | ✅ | **Checkpoint: MVP source decided (ADR-0008)** |
| 4 | Sun 29 Nov | S2 ETL | ✅ | Backfill moved to the cloud (Supabase + GitHub Actions) |
| 5 | Mon 30 Nov | S2 ETL + PySpark | ✅ | Backfill complete; official notebooks 02/03/04/06 run; Sprint 2 approved; **Sprint 3 work done same evening (ahead of plan)** |
| 6 | Tue 1 Dec | S2 done · S3 · S5 start | ⏳ | **Checkpoint: data in Postgres** |
| 7 | Wed 2 Dec | S3 · S5 | 🟡 | Sprint 3 approved; Sprint 4 started early with weather ingestion (ADR-0013) |
| 8 | Thu 3 Dec | S3 done · S4 · S5 | 🟡 | Horizons decided (ADR-0012). Forecasting library, FastAPI service, Django forecast store and the React app (9 pages) built and tested; model training on Colab pending |
| 9 | Fri 4 Dec | S4 · S5 | ⏳ | |
| 10 | Sat 5 Dec | S4 · S5 · S6 prep | ⏳ | |
| 11 | Sun 6 Dec | S4 done · S5 | ⏳ | **Checkpoint: FastAPI serves selected model** |
| 12 | Mon 7 Dec | S5 · S6 | ⏳ | |
| 13 | Tue 8 Dec | S5 done · S6 | ⏳ | **Checkpoint: app on real data** |
| 14 | Wed 9 Dec | S6 | ⏳ | |
| 15 | Thu 10 Dec | S4 done · S6 | 🟡 | Sprint 4 merged to `main` (CI green); assistant runs on real tools in template mode (no LLM key yet). **Checkpoint: assistant on real tools** |
| 16 | Fri 11 Dec | S7 | ⏳ | |
| 17 | Sat 12 Dec | S7 → **ADR-0015** | 🟡 | Owner: forecast every commodity that can be forecast honestly (ADR-0015); **Sprint 7 (deployment) moves after the MVP stop**. Code + tests done; Colab re-run pending |
| 18 | Sun 13 Dec | S7 done — **MVP target** | ⏳ | Local production-like deployment (no VPS) |
| 19–21 | 14–16 Dec | Buffer | ⏳ | P0 slippage only |

## Cloud migration log (2026-11-28 → 29)

| When (PKT) | Event | Evidence / outcome |
|---|---|---|
| 28 Nov 11:19, 12:17 | PC slept **on battery** (AC-only sleep setting didn't apply) → local backfill stopped at 2,152 pages | Windows Event 42; motivated ADR-0011 |
| 28 Nov 14:00–14:30 | Local DB → **Supabase** (pg_dump/pg_restore, PostgreSQL 17.12 both sides); 2,152 raw payloads → **Supabase Storage** (SHA-256 verified, provenance kept) | row counts identical on all tables; 5/5 random payload spot-checks OK |
| 28 Nov 17:09–22:39 | First GitHub Actions backfill chunk | run #8: 2,918 pages, **0 failed**, 12,568 rows, clean stop at 330-min budget (2022-04-13) |
| 28 Nov 22:39 → 29 Nov 11:00 | 7 runs **not started**: "recent account payments have failed or your spending limit needs to be increased" (private-repo Actions minutes) | no code ran; daily updates missed 28–29 Nov |
| 29 Nov | Repo made public; history rewritten (git-filter-repo): real AMIS excerpts → synthetic fixtures, personal paths removed, author email → GitHub noreply; old repo **deleted and recreated** so orphaned commits are gone | old SHAs return 422; secrets re-added (11/11) |
| 29 Nov 17:00 | Daily update on new repo | AMIS 9 pages / 9 new rows, PBS 23 unchanged; freshness: AMIS fresh (29 Nov) |
| 29 Nov 17:02 | Backfill resumed on new repo (one-query resume, < 1 min) | loading 2022-04-12 backwards, ~6 s/page |
| 29–30 Nov | GitHub's own `schedule`/`push` triggers never fired on the recreated repo → **Supabase `pg_cron` + `pg_net` dispatcher** (`deployment/supabase/scheduler.sql`, token in Vault) calls `workflow_dispatch` at 07:30 + 19:00 PKT | `apply_scheduler.py --test` → HTTP 204; 30 Nov 19:00 PKT cron run started the daily workflow, which succeeded |
| 30 Nov | **Backfill complete**: daily 2019-01-01 → 2026-11-30, weekly (Wednesdays) 2008–2018 | 10,407 AMIS pages parsed, **0 failed**, 50,846 observations, 43 series (notebook 02) |

## Owner decisions recorded (2026-11-27)

| # | Question | Answer | Effect |
|---|---|---|---|
| 1 | Project location | Keep `ZariyaAI\Zariya` | No change |
| 2 | LLM provider | Free open-weight models via **Groq or OpenRouter** | ADR-0007 revised; `.env.example` updated |
| 3 | LangSmith key | None for now | Tracing disabled; local evaluators; remote trace "awaiting credentials" |
| 4 | VPS | None | Sprint 7 = local production-like Compose + VPS runbook |
| 5 | GitHub repo | Not created yet | Git stays local; **no commits made yet** — tell me when to commit |
| 6 | Admin UI | "Whatever is better for the app" | ADR-0009: Django Admin + read-only React admin overview |

## Sprint 0 — ✅ complete (approved 2026-11-27)

All 17 initialisation items delivered with evidence (see evidence log); owner review done.

## Sprint 1 checklist — Data source feasibility

| # | Item | Status | Evidence |
|---|---|---|---|
| 1 | uv project env, Python 3.12, pinned (`uv.lock`) | ✅ | `uv sync` → 108 packages; imports OK (pandas 3.1.1, requests 2.34.2, jupyterlab 4.6.6) |
| 2 | Shared config + utilities (`zariya_common`) | ✅ | `settings.py`, `hashing.py`, `timeutils.py`, `notebook_runs.py` |
| 3 | Polite HTTP client (UA, ≥5 s/host, retries, Retry-After, robots.txt per RFC 9309) | ✅ | `pipelines/ingestion/http.py`; 9 tests |
| 4 | Immutable raw store (gzip, sha256, `.meta.json`, dedup, read-only, tamper check) | ✅ | `pipelines/ingestion/raw_store.py`; 6 tests |
| 5 | AMIS client + parsers (date form, grid, listing, units, date-mismatch guard) | ✅ | `sources/amis.py`; 8 tests on trimmed real-page fixtures |
| 6 | PBS SPI Appendix-A parser (all 17 cities, 3 blocks) | ✅ | `sources/pbs.py`; 3 tests (synthetic workbook); real file → 884 rows |
| 7 | KP FMIS + Open-Meteo request helpers | ✅ | `sources/kp_fmis.py`, `sources/open_meteo.py` |
| 8 | Headless notebook runner | ✅ | `scripts/run_notebook.py` (verified) |
| 9 | Manual inspection of all 5 sources | ✅ | `docs/DATA_SOURCES.md` §3 |
| 10 | `01_source_audit.ipynb` created | ✅ | 27 cells; Claude's **smoke run** (reduced scope) succeeded in 140 s |
| 11 | **Full run of notebook 01 by owner** | ✅ | run `20261127T093418Z`: success, 894 s, 174 requests (all 200), 0 AMIS errors |
| 12 | Review full-run outputs; finalise coverage, cadence, thresholds | ✅ | DATA_SOURCES.md §4 (2012 empty-grid gap found) |
| 13 | ADR-0008 MVP source selection | ✅ Accepted | — |
| 14 | Docs updated (DATA_SOURCES, ADR-0007/8/9, SPRINT_PLAN, README, CLAUDE.md, workflow) | ✅ | — |
| 15 | Test suite | ✅ | `uv run pytest` → 26 passed (Sprint 1 scope) |

**Acceptance criteria status:** every source has an evidence-backed status ✅; at least one P0-usable source (AMIS) ✅;
no access restriction bypassed ✅ (Open-Meteo skipped because of its robots.txt); full coverage profile ✅. **Sprint 1 complete.**

## Sprint 2 groundwork done in parallel (2026-11-27, while notebook 01 ran) — not a completed sprint

| Item | Status | Evidence |
|---|---|---|
| Catalog seed (sources, units, 11 commodities, aliases, 3 cities, 6 markets) | ✅ | `packages/zariya_common/config/catalog_seed.json` |
| Processing: transform → standardize (PKR/kg) → validate (7 rules) → dedup | ✅ | `pipelines/processing/*`; 14 tests |
| Django 5.2 core: custom user, catalog/sources/prices/ingestion models, migrations, Django Admin (ADR-0009) | ✅ | `backend/django_core`; `manage.py check` clean |
| `load_catalog_seed` command (idempotent) | ✅ | test |
| Idempotent observation upsert with revisions + provenance (RawFetch) | ✅ | end-to-end test on real AMIS fixture: re-run inserts 0; revision recorded; older payload can't roll back |
| Freshness status logic (fresh/delayed/stale/source_unavailable/no_data) | ✅ | 7 tests |
| `docker-compose.yml` (PostgreSQL 17) | ✅ | `docker compose up -d db` → healthy; PostgreSQL 17.12; bound to 127.0.0.1:5432 only |
| Migrations + seed on PostgreSQL | ✅ | `migrate` OK; `load_catalog_seed` run twice → 2nd run created=0 (idempotent) |
| Tests on PostgreSQL | ✅ | 53 passed (5.9 s). Fix: `POSTGRES_HOST=127.0.0.1` — on Windows `localhost` tries IPv6 `::1` first and the connection hung forever; Django now also has a 10 s connect timeout |
| Full suite | ✅ | `uv run pytest` → **53 passed** |

## Sprint 2 checklist — Data engineering & storage (started 2026-11-27, branch `sprint-2`)

| # | Item | Status | Evidence |
|---|---|---|---|
| 1 | Initial commit on `main`; Sprint 2 on branch `sprint-2` | ✅ | `4f15a46` |
| 2 | `ingest_amis` (incremental / resumable backfill, newest first, advisory lock, failure cut-off, IngestionRun + issues) | ✅ | 6 job tests; live incremental run #1: 9 pages, 46 inserted, 0 failed |
| 3 | `ingest_pbs` (latest weekly annex → retail) | ✅ | live run #3: 23 unchanged (idempotent), 1 rejected (Lahore rice IRRI = 0) |
| 4 | Bug found live & fixed: issue code > 40 chars left run #2 "running" | ✅ | migration `ingestion.0002`; run finalisation now saves status first; run #2 marked failed with explanation |
| 5 | `freshness_report` (per source and per series) | ✅ | live output: all loaded series fresh |
| 6 | Scheduler `run_scheduler` (APScheduler, cron from env, safety switch) | ✅ | 3 tests; `--list` shows AMIS 19:00 + 07:30 daily, PBS Fri/Sat 18:00 |
| 7 | **AMIS backfill phase A** 2019-01-01 → 2026-11-26 (8,661 pages) | ✅ completed in the cloud 2026-11-30 (see cloud log) | 1st run (23:14) crashed at 23:50 after 328 pages / 1,349 rows on an unhandled `ChunkedEncodingError` (AMIS dropped a connection mid-body) → fixed: client retries it, job treats any network error on a page as a failed page; 3 regression tests. Resumed 23:51 PKT; **stopped again at 23:57:50 when Windows went to sleep** (Event 42; Docker stopped too) after 417 pages. Fixes: owner approved `powercfg /change standby-timeout-ac 0` (2026-11-28 09:28); jobs now auto-close runs left 'running' by a dead process (test added). Resumed 2026-11-28 09:28 PKT, log `logs/backfill_A_20261128_092859.log` |
| 8 | Notebooks 02, 03, 04 (generated from `notebooks/_build/build_de_notebooks.py`) | ✅ | official runs on the full cloud data: 02 `20261130T150003Z`, 03 `20261130T150047Z`, 04 `20261130T150131Z` (all success; 02 + 04 inventory/raw reads now storage-aware for Supabase Storage) |
| 9 | Notebook 06 PySpark experiment | ✅ official run `20261130T164434Z` (1 full year: 1,110 pages → 5,384 rows; Pandas ≡ PySpark; Pandas 2.20 s vs Spark 4.89 s + 19.3 s start-up, ~1.56 GB JVM; **decision: keep Pandas**). Preliminary: | run `20261128T053545Z`: Pandas ≡ PySpark (341 rows, 0 diffs); Pandas 0.23 s vs Spark 2.9 s + 38.7 s start-up, ~1.3 GB JVM; Parquet write blocked by Windows winutils (documented). Android JBR lacked `jdk.incubator.vector` → Temurin 21 ZIP (sha256-verified) via `SPARK_JAVA_HOME` (owner approved). See PYSPARK_ETL_DECISION.md |
| 10 | ADR-0004 accepted; ADR-0010 natural key & revisions | ✅ | docs/decisions |
| 11 | Test suite | ✅ | 75 passed (`uv run pytest`, 2026-11-30); CI runs the suite on a PostgreSQL service |
| 12 | Official notebook runs (02, 03, 04, 06) + review | ✅ | 02: 50,846 obs, 43 series, 0 failed pages. 03: 0 duplicates, 50,820 valid, 3 suspect, 1,650 large day-to-day jumps **flagged only** (review in Sprint 3), 231 out-of-catalog source names. 04: daily panel 131,003 rows (50,823 observed; gaps left empty, never filled). 06: see #9. First 06 attempt was killed by Windows for low memory (Docker Desktop + browser open); re-run with Spark driver memory 1 GB succeeded |
| 13 | Backfill phase B — **weekly sample** 2008-01-01 → 2018-12-26 (`--step-days 7`) per ADR-0011 | ✅ | GitHub Actions job `weekly-2008-2018`; included in the 10,407 pages / 0 failed above |
| 14 | `docs/OPERATIONS.md` (how to run/monitor/troubleshoot ingestion) | ✅ | linked from README + CLAUDE.md |
| 15 | Cloud move (ADR-0011): Supabase Postgres + Storage raw zone (`S3RawStore`), GitHub Actions CI/backfill/daily, Supabase `pg_cron` dispatcher | ✅ | cloud migration log above; PC no longer needed for collection |

**Acceptance criteria status:** AMIS history loaded idempotently with provenance (raw hash per row) ✅; daily
incremental updates running automatically without the PC ✅; data-quality profile and cleaned panel produced from the
real data ✅; PySpark experiment run with a correctness check and a documented decision ✅; tests green ✅.
Known limitations (documented, not blockers): Spark Parquet writes on Windows need winutils; GitHub schedule triggers
replaced by the Supabase dispatcher. **Sprint 2 complete — approved by owner 2026-11-30.** PC sleep-on-charger restored to 15 min the same day (`powercfg /change standby-timeout-ac 15`, verified 0x384 s).


## Sprint 3 checklist — EDA & analytics foundation (started 2026-11-30, branch `sprint-3`)

| # | Item | Status | Evidence |
|---|---|---|---|
| 1 | Review of notebook 03's 1,650 "suspicious jumps" | ✅ | 46 isolated one-value spikes (data errors), 319 small moves in sticky series over-flagged by the robust z-score, 1,285 real market moves (`jump_rule_comparison.csv`) |
| 2 | Shared analytics module `zariya_common.analytics.series` (representative price, W-WED/M resampling, % change, moving averages, change-over-N-days, seasonal profile, YoY, isolated-spike rule, coverage, naive errors) | ✅ | 13 unit tests on hand-computed fixtures (incl. a real onion spike pattern) |
| 3 | Notebook 05 `05_feature_engineering_and_eda.ipynb` (built from `notebooks/_build/build_eda_notebook.py`; reads the notebook-04 panel, no DB needed) | ✅ | official run `20261130T172611Z`, success, 10 s: 20 series, 56 isolated spikes, coverage, weekday gaps, trends, seasonality, volatility, market correlation, weekly-definition check, naive errors, eligibility; figures `artifacts/figures/eda/` |
| 4 | Forecast frequency & horizons decided from data | ✅ | **ADR-0012**: weekly (W-WED) FQP, horizons 1/2/4 weeks (8/12 evaluated only), 16 eligible series, naive-scaled promotion gate, training 2019+ |
| 5 | Django analytics app + DRF (`/api/v1/`: catalog, prices latest/history, analytics summary/trends/seasonality/compare, health/data) | ✅ | `apps/analytics/*`; djangorestframework 3.18.3; contract in ARCHITECTURE §5.1 |
| 6 | API tests (hand-computed values + parity with the shared functions, gaps not filled, spikes excluded, invalid rows never used, 400/404 errors) | ✅ | 13 tests in `tests/test_analytics_api.py`; full suite **101 passed** |
| 7 | Parity on the real data: API service layer (cloud DB) vs notebook 05 outputs | ✅ | 5 series (tomato Lahore, onion Faisalabad, potato Multan, basmati Lahore, wheat Faisalabad), 843–943 weeks each: weekly means **identical** (max diff 0.0), weekly history endpoint within its 2-decimal rounding (≤ 0.005), seasonal index identical, isolated-spike sets identical, same row counts as the panel; `scripts/check_analytics_parity.py` → `artifacts/metrics/analytics_parity.json` |
| 8 | Robustness: notebook DB loader streams rows in chunks | ✅ | cloud DB transfers were being cut off on a slow link (2026-11-30 evening: "SSL connection has been closed unexpectedly") |
| 9 | Docs: ADR-0012, ML_EXPERIMENTS §0 data facts + gate, ARCHITECTURE §5.1, DECISIONS index | ✅ | — |
| 10 | 34 Tier A AMIS commodities (18 vegetables, 4 fruits, 9 pulses, 2 grains, jaggery) loaded from the raw zone by `reprocess_amis --without-data` (GitHub Actions `reprocess-amis.yml`, manual; no AMIS requests) | ✅ | Run **#18** (30 Nov 22:47 → 1 Dec 04:17 PKT): status `partial`, "time budget of 330 min reached after raw fetch id 2032"; 2,025 pages, 121,592 rows parsed, **56,728 inserted**, 0 rejected. Pages go in RawFetch id order (newest dates were downloaded first), so all 34 commodities now have data for **2025-01-22 → 2026-12-02** only (daily updates add new days). Remaining ≈ 8,400 pages (2019–2024 daily + 2008–2018 weekly) ≈ 4–5 more runs at ~6 pages/min. **To do:** re-run the workflow until a run ends `success` (re-runs resume run #18's commodity set after id 2032); start each run after the 07:30 PKT daily update so it ends before the 19:00 one (both hold the `ingest_amis` lock). Checked 2026-12-02 by read-only DB query: 45 catalog commodities, 107,953 observations; `potato_store` (an original catalog item, not Tier A) still has no data |

**Acceptance criteria:** coverage/missingness per series quantified ✅ (`series_coverage.csv`, `weekday_profile.csv`);
horizon choice justified by data ✅ (ADR-0012); analytics endpoints match notebook computations on the same data
✅ (exact on 5 real series; 2-decimal rounding only). **Sprint 3 complete — approved by owner 2026-12-02.**

**Owner review 2026-12-02:** ADR-0012 decisions A–E and G approved as proposed. **F changed:** forecast every
commodity in all three cities (21 series). Claude's implementation (owner: "choose what is best"): all series with
history are used in training/evaluation; a forecast is *served* only when the series passes the freshness/history gate
(16 today), otherwise "forecast unavailable: no AMIS price since <date>"; series switch on automatically when
publishing resumes. Not done: forecasting from stale data or another city's prices. Tests at review: `uv run pytest` →
103 passed. Remaining Tier A reprocess (#10) runs in parallel and does not block Sprint 4.

## Sprint 4 checklist — Forecasting experiments (started 2026-12-02, branch `sprint-4`)

| # | Item | Status | Evidence |
|---|---|---|---|
| 1 | **Owner decision: use Open-Meteo weather** (non-commercial semester project, CC BY 4.0 credit) | ✅ | ADR-0013 (2026-12-02); DATA_SOURCES S5; README "Data credits" |
| 2 | Live API check (Lahore, 18 Nov → 2 Dec) | ✅ | HTTP 200 JSON, units °C/mm, Asia/Karachi; today's value incomplete → store up to yesterday |
| 3 | Weather ingestion: `City.latitude/longitude` (seeded), app `apps.weather` (`WeatherDaily`), parser `open_meteo.parse_daily`, job `run_weather` (yearly requests, raw zone + RawFetch provenance, plausibility rules, idempotent upsert with revisions), command `ingest_weather`, freshness from weather days | ✅ code + tests | 18 new tests (synthetic payloads); full suite **121 passed** (2026-12-02); `makemigrations --check` clean |
| 4 | Automation: `ingest-weather-backfill.yml` (manual, once: migrate + seed + 2008 → yesterday), `weather` job in `ingest-daily.yml` (last 14 days), local scheduler job `weather_daily` | ✅ code | YAML validated; not run yet |
| 5 | **Weather history loaded into the cloud DB** | ✅ | Run **#33** `ingest_weather_backfill` (GitHub Actions, dispatched via Supabase 2026-12-02 20:34 PKT): success in 6 min, 57 requests / 0 failed, **20,730 rows inserted**, 0 rejected, 0 issues; 57 raw payloads registered (all parsed). Lahore, Faisalabad, Multan: **6,910 days each, 2008-01-01 → 2026-12-01**, no missing values; mean temperature 23.8 / 24.7 / 25.7 °C, max 46.5 / 46.9 / 48.9 °C. Daily `weather` job in `ingest-daily.yml` keeps it current |
| 5b | **34 Tier A reprocess automated**: Supabase job `zariya-reprocess-chain` (`deployment/supabase/reprocess_chain.sql`) re-dispatches `reprocess-amis.yml` every time a run stops at its time budget; removes itself after a `success` run or 3 failures in a row | ✅ | Installed by owner 2026-12-02 20:35 PKT; first dispatch HTTP 204. **First run failed** (GitHub run 46916600320) in its `load_catalog_seed` step: PostgreSQL *deadlock* with the weather backfill running at the same time (`update_or_create` takes `SELECT … FOR UPDATE` on every seed row vs the ingestion's FK locks on `catalog_city` / `sources_datasource`). Fix: the seed loader now writes only changed fields and leaves unchanged rows untouched (regression test; suite **122 passed**). Chain fixed to also stop after 3 dispatches that never create a run (re-applied by owner). Check: `uv run python deployment/supabase/apply_reprocess_chain.py --status`. **Finished:** runs #34, #35, #39, #40 partial (time budget) → **run #47 success** (3 Dec 16:32 → 19:18 UTC, last raw fetch id 10530); the chain removed itself 19:30 UTC ("last reprocess run succeeded"). Rows inserted by the chain runs: 41,171 + 43,561 + 45,023 + 53,231 + 28,125 = 211,111 (checked 2026-12-06 with `apply_reprocess_chain.py --status`) |
| 6 | **Plan for Sprints 4–7 approved by owner (2026-12-03):** ML notebooks run on **Google Colab**; Sprint 4 and Sprint 5 interleaved (review stop after each); Groq/OpenRouter key to be created before Sprint 6 | ✅ | Day-by-day schedule in the approved plan (Day 8 → 18) |
| 7 | `pipelines/forecasting` library: `config` (ADR-0012 problem), `data` (weekly panel with the API's rules, serving gate, weekly weather + train-only climatology, anchor), `features` (lags/momentum/volatility on the past only, log-ratio target, weather anomalies), `splits` (expanding walk-forward, train rows only with targets known at refit), `metrics` (MAE/RMSE/sMAPE/naive-scaled MASE on identical pairs), `baselines` (naive, seasonal naive, MA4), `evaluate`, `registry` (metadata + explicit promotion gate) | ✅ code + tests | `pipelines/tests/test_forecasting.py` (14 tests incl. leakage: scrambling data after a cutoff leaves every feature at earlier origins unchanged) |
| 8 | Models: global XGBoost (direct, per horizon), per-series ARIMA + Fourier (Kalman filter skips gaps; params fitted per fold, re-filtered per origin), global GRU/LSTM (PyTorch, masked loss, time-ordered early stopping) | ✅ code + tests | `test_forecasting_models.py`: each model's forecasts at origins ≤ cutoff identical after scrambling later data (GRU run with CPU torch installed locally for the check); new `ml` dependency group (xgboost 3.4.1, statsmodels 0.15.0, scikit-learn 1.9.1) |
| 9 | ML dataset snapshot for Colab: `export_ml_dataset` (weekly panel + weather + gate status + manifest with sha256; id = `<as_of>_<sha8>`), workflow `ml-dataset.yml` → private bucket `exports/ml/` (by id + `latest`); `cloud_results.py --prefix/--paths` | ✅ code + tests | `test_ml_snapshot.py` (weekly values identical to the analytics rules, invalid rows and spikes excluded, gate reasons, hashes); full suite **142 passed** (2026-12-03). Not run in the cloud yet (needs `main`) |
| 10 | **FastAPI ML service** (`backend/fastapi_ml/app`): `GET /health`, `GET /v1/models`, `POST /v1/forecast`; shared Pydantic contract `zariya_common.schemas.forecast`; reads history only through SQL views `v_price_observation` / `v_weather_daily`; ADR-0012 serving gate before every forecast; internal token; typed `ErrorResponse` for every failure (no model 503, gate refusal 409 with reason + last date, unknown 404, bad horizon 422, DB down 503). Inference module `pipelines/forecasting/inference.py` (loads the production model by family: XGBoost JSON per horizon, ARIMA parameter spec, GRU/LSTM state dict) + `fit_final` / `save` / `load` per model | ✅ code + tests | `backend/fastapi_ml/tests/test_ml_api.py` (9 tests, fake repository + tiny XGBoost trained on synthetic data in a temp dir); `test_forecasting_inference.py` (save → promote → load → forecast for all 3 families). Started against the real Supabase DB on 2026-12-03: `/health` → `database: ok`, `model_loaded: false` (nothing promoted yet — expected); wrong token → 401 |
| 11 | **Colab ML notebooks** `notebooks/machine_learning/01–05` (generated by `notebooks/_build/build_ml_notebooks.py`): 01 snapshot + gate + coverage + folds + baselines, 02 ARIMA, 03 global XGBoost (plain / + weather / + 2008–2018 ablation), 04 GRU + LSTM, 05 same-pairs comparison → ranking → final fit → registry → `promote` (gate) → serving smoke test. Helper `zariya_common.utilities.colab` (Colab Secrets, sha256-verified snapshot download, results up/down via the private bucket); `pipelines/forecasting/experiment.py`; ADR-0014 | ✅ code + tests | `test_forecasting_experiment.py` (10 tests: fake bucket, damaged/foreign archives refused, results round trip, snapshot reader, stored predictions align back, ablation trains on more rows, ranking, final fit is servable). Smoke run of all 5 notebooks end to end on a **synthetic** snapshot (QUICK, local, 2026-12-03): all OK in 4–15 s each; the promoted smoke model loads and forecasts through `load_forecaster`. No real-data results yet |
| 12 | One-click Colab notebook `00_run_all_on_colab` (runs 01→05, uploads executed notebooks + model) and `scripts/publish_model.py` (download → `sync_model_registry` → temporary ML service → `regenerate_forecasts`); snapshot panel cut at the last complete week; torch in a separate `dl` group | ✅ code + tests | Real snapshot **`2026-12-04_be016995`** built from Supabase on 2026-12-04 (20 series with data, 17,082 observed series-weeks, weeks 2008-01-02 → 2026-12-09 (the running week; cut to complete weeks when read), weather 20,733 rows to 2026-12-02; 15/21 pass the serving gate) and uploaded to `exports/ml/` (+ `latest`). QUICK run of 00 → 01–05 on this snapshot locally: all OK (≈ 2 min, no upload, nothing promoted). Supabase `migrate` applied (forecasts 0001 + 0002) on 2026-12-04 |
| 12b | **Resumable run-all** (owner request 2026-12-09): `00_run_all_on_colab` skips notebooks already finished for the snapshot (bucket archive or local `DONE.json`), uploads each notebook's executed copy right after it runs, `FORCE` to rerun; QUICK results stored as `<notebook>-quick` | ✅ code + tests | `test_resume_bookkeeping`; local synthetic QUICK runs: run 1 all 5 OK, run 2 all 5 skipped, after deleting 04/05 results only 04 + 05 ran (2026-12-09) |
| 13 | Full Colab run (owner: one click) → review of the real results → production model | ✅ | First attempt 2026-12-04 finished only 01 (Colab disconnect during 02). Resumed run **2026-12-09** (Colab T4, commit `686650a`): 01 skipped (resume), 02 ARIMA done 14:20 PKT, 03 XGBoost (3 variants) 14:35, 04 GRU+LSTM on `cuda` (60 epochs, gru 87 s, lstm 79 s) 14:38, 05 14:38. Same-pairs MASE vs naive (h1 / h2 / h4; 20 series, 52 folds, ~3,300 pairs per horizon): **xgb_from2008 0.991 / 0.969 / 0.946 (only gate pass)**; xgb 0.980 / 1.001 / 1.009; xgb_weather 0.975 / 1.015 / 1.033; arima 0.989 / 1.011 / 1.028; lstm 1.107 / 1.059 / 1.045; gru 1.098 / 1.074 / 1.065. **Promoted `xgb_from2008/2026-12-04_be016995`** through the gate (`production.json`, promoted 09:38 UTC). `scripts/publish_model.py` on 2026-12-10: registry synced (1 model, production), forecast run 1 `success`: **15 series served, 6 unavailable** (gate reasons: Lahore potato < 80 % recent weeks, Multan wheat / Lahore sugar / Lahore wheat / Multan basmati stale, Lahore IRRI no AMIS data), 0 failed; 45 points stored, based on observations to 2026-12-10. Honest reading: the winning model is only 1–5 % better than the naive forecast; weather features and RNNs did not help on this data | Executed notebooks in `artifacts/notebook_runs/` (downloaded from the bucket); OPERATIONS §7 |
| 14 | **Pretrained foundation models, zero-shot** (owner request 2026-12-10): `pipelines/forecasting/models/foundation.py`; notebooks `04b_chronos_zero_shot` (Chronos-3 mini, Chronos-3 small, Chronos-2) and `04c_timesfm_zero_shot` (TimesFM 2.5) in the one-click run; serving support (`foundation_config.json`, pinned Hugging Face revision); `dl` group += `chronos-forecasting` 3.0, `timesfm[torch]` 3.0.2. Licences checked on Hugging Face: all Apache-2.0; TimesFM 3.0 excluded (non-production weights). Also: 00 reruns every later notebook once one has run; 05 fetches the promoted model and compares the production method **re-scored on the same pairs** (`registry.promote(production_metrics=...)`) - the QUICK test showed the stored 52-fold MAE would have wrongly blocked every candidate | ✅ | `test_forecasting_foundation.py` (6 tests, fake predictor: context ends at last observation and never after the origin, lag step, walk-forward alignment, serving round trip, re-scored promotion). Local QUICK run of 00 on the real snapshot (CPU, 2026-12-10): all 7 notebooks OK in 5.4 min; QUICK only (last 3 folds, first model per library) - MASE h1/h2/h4: chronos3_mini 0.60 / 0.40 / 0.63, xgb_from2008 0.89 / 0.84 / 0.76, timesfm25 0.92 / 0.99 / 0.98 (12 origins - **not conclusive**, full Colab run needed); 80 % range coverage chronos3_mini 0.72-0.77, timesfm25 0.65-0.80. Serving path checked with the real Chronos-3 mini weights. Full suite **194 passed** **Full Colab run 2026-12-10** (T4, commit `31a3d8c`; 01–04 skipped by resume; 04b 173 s, 04c 65 s, 05 at 13:08 PKT). Same pairs (~3,300 per horizon), MASE h1 / h2 / h4: **chronos3_small 0.593 / 0.553 / 0.703**, chronos3_mini 0.702 / 0.637 / 0.729, timesfm25 0.963 / 0.944 / 0.912, xgb_from2008 0.991 / 0.969 / 0.946, chronos2 1.055 / 0.978 / 0.924 (fails h1). 80 % range coverage chronos3_small 0.79–0.88. ~~Promoted `chronos3_small/2026-12-04_be016995`~~ (**invalid - see row 15, rolled back**) (gate vs naive and vs xgb_from2008 re-scored on the same pairs; previous = xgb_from2008). Checks before publishing: the gain holds in every half-year 2023H1–2026H2 (0.50–0.70, incl. the months just before the model's Dec 2026 release, so it does not look like memorised data), best on perishables (tomato / onion 0.55–0.59, potato 0.47–0.50), smaller on sugar (0.76–0.79) and wheat (0.95–0.96); worse than naive on Faisalabad basmati 1.19, Faisalabad IRRI 1.11, Lahore basmati 1.06 (xgb was worse there too). `publish_model.py` 2026-12-10: forecast run 2 success, 15 served / 6 unavailable / 0 failed. Fixes found on the way: weights are loaded once before the ML service starts (first load 131 s); `CONN_MAX_AGE` now 0 by default (`POSTGRES_CONN_MAX_AGE`) - with 60, `runserver` threads kept Supabase connections open and filled the 15-client session pooler (EMAXCONNSESSION) |
| 15 | **Sprint 4 self-review (owner request 2026-12-10)** | ✅ | (1) **Look-ahead in the Chronos-3 evaluation** (row 14 numbers are INVALID): `cross_learning=True` default + 4 origins per batch. Production **rolled back to `xgb_from2008`** (forced, reason recorded), forecast run 3 success (15 / 6 / 0), invalid 04b + 05 + models moved to `exports/ml_runs_superseded/`; fix = one call per origin + `cross_learning=False`, 2 new tests. The local CPU re-run was stopped by the OS (low memory) -> re-run on Colab (resume reruns 04b, 04c, 05). (2) Forecast label `based_on_last_observation_date` named a price the model did not use (running week) -> now the last observation inside the complete weeks; Django `stale_forecast` now means 'a newer complete week exists' (tests). (3) XGBoost gain is small: 95 % bootstrap h1 [0.961, 1.024], h2 [0.935, 1.004], h4 [0.902, 0.992]. (4) Gate is an aggregate: per series the served model is worse than naive for basmati / IRRI (Faisalabad, Lahore basmati) - per-series fallback to naive = follow-up. (5) `ML_EXPERIMENTS.md` experiment log filled (was empty). Executed notebooks: 0 errors, only harmless warnings (old `bottleneck` on Colab, no `HF_TOKEN`) | Full suite **258 passed** (with `api`, `ml`, `dl` groups) |
| 16 | **Leak-free Chronos re-run → production `chronos3_small`** (owner ran Colab 2026-12-10 17:53–17:59 PKT, commit `fbcf816`) | ✅ | MASE h1 / h2 / h4: chronos3_small 0.946 / 0.913 / 0.870, chronos3_mini 0.966 / 0.929 / 0.891, timesfm25 0.963 / 0.944 / 0.912, xgb_from2008 0.991 / 0.968 / 0.946. Bootstrap 95 % vs xgb_from2008: [0.929, 0.981] / [0.915, 0.972] / [0.889, 0.953] (significant). Mean % error 5.8 / 9.2 / 13.3 % (naive 6.3 / 10.7 / 16.8 %); within ±10 %: 81 / 70 / 62 %. Promoted by notebook 05 (gate vs naive and vs xgb_from2008 re-scored on the same pairs). `publish_model.py`: run 4 failed (Django ML client 10 s ReadTimeout on the first, cold request - ~8 s); fix: publish uses 60 s and reports a failed run instead of 'done', Django default timeout 30 s. Run 5 success: 15 served / 6 unavailable / 0 failed; label now `based_on_last_observation_date` = 2026-12-09 (last complete week) | ML_EXPERIMENTS §7; executed notebooks in `artifacts/notebook_runs/` |
| 17 | **Final self-review of the served result** (owner request 2026-12-10) | ✅ | Executed 04b / 04c / 05 re-runs: 0 errors (commit `fbcf816`); production metadata complete (snapshot sha256, commit, pinned revision `807c0396`, same-pairs metrics). API end to end (`/api/v1/forecasts/` tomato Lahore): model chronos3_small, origin 2026-12-09, based on 2026-12-09, no warnings; overview 15 / 21 served; registry chronos3_small production, xgb_from2008 archived. Fixed: (a) the forecast page's `actual` list included the running week (1 day of prices, week ending 2026-12-16) next to the forecast for that same week -> complete weeks only (test); (b) the model card said 'Trained on data up to' for a zero-shot model -> 'Pretrained, not trained on our prices'. Open, not blocking: serving needs torch + chronos + a one-time ~311 MB weight download (memory not measured yet; size it in Sprint 7, bake the pinned weights into the image); per-series naive fallback for basmati / IRRI Faisalabad / wheat; 80 % ranges not served yet. Django forecast tests 21 passed; frontend 16 passed + `tsc` clean (one flaky run, passed on re-run) |
| 18 | **Chronos-2 fine-tuned with LoRA** (owner request 2026-12-11): `pipelines/forecasting/models/finetune.py`, notebook `04d_chronos2_lora` (in the one-click run 00 and in 05's candidates). Chronos-3 cannot be fine-tuned (`Chronos3Pipeline.fit` raises NotImplementedError in chronos-forecasting 3.0.0), so the base is `amazon/chronos-2` (pinned revision) with `Chronos2Pipeline.fit(finetune_mode="lora")`: r 8, alpha 16, attention q/k/v/o + output layer, lr 1e-5, 1000 steps, batch 256, context 512. Variants `chronos2_lora` (prices) and `chronos2_lora_wx` (+ past weekly temperature / rainfall of the city as covariates; future weather never given). Leak-free: one fine-tune on weeks <= 2023-01-04 (first origin), scored on the same 52 folds, one call per origin, `cross_learning=False`; zero-shot Chronos-2 scored next to it. Serving: family `foundation_ft` (`lora_adapter/` ~4.7 MB + pinned base); weather variant lists `wx_` features so the ML service passes weather. `dl` group += `peft` 0.22 (`require_peft()`: without peft the library silently does FULL fine-tuning). **Bug found and fixed**: the library returns the fine-tuned model in training mode (dropout on) - the same input gave forecasts 33 PKR/kg apart; now `eval()` (reload matches to 1e-4) | ✅ code + tests; full Colab run pending | `test_forecasting_finetune.py` 9 tests (cutoff, past-only aligned covariates, lag step, one call per origin, eval mode + no cross-learning, peft required, final fit + serving round trip). Real-weights CPU smoke: 1,206,912 trainable of 120,684,576 parameters (1.0 %), save/reload identical. Local QUICK run of 04d on the real snapshot (CPU, 10 steps, last 3 folds, 2026-12-11): success in 183 s, 0 errors - LoRA = zero-shot after 10 steps as expected (MASE h1 0.93 both), **not a result**; full run on Colab T4 needed |

## Sprint 5 checklist — Web app (started 2026-12-03, interleaved with Sprint 4)

| # | Item | Status | Evidence |
|---|---|---|---|
| 1 | **Design direction** by `/design-grill` with the owner → `DESIGN-BRIEF.md` (phone-first mandi trader; honest / grounded / precise / calm / local; light, cool, muted blue `#1D5FAE`, green / amber / red only for status; Inter + Noto Nastaliq Urdu; 8 px flat; subtle motion; defining screen = phone dashboard). Owner also chose English UI + Urdu names | ✅ | `DESIGN-BRIEF.md` (decisions + ruled-out list) |
| 2 | Django `apps.forecasts`: `ModelVersion` (mirror of the file registry; production only from `production.json`), `ForecastRun`, `ForecastPoint`, `SeriesForecastStatus`; view-only admin; migration with the two ML read views; commands `sync_model_registry`, `regenerate_forecasts` (FastAPI client with timeout + retry; ML down / no model → run `failed`, last good forecasts stay served); scheduler job `forecasts_daily` (20:00 PKT) | ✅ code + tests | `tests/test_forecasts_api.py` (20 tests: served / gate-refused / model error / ML down / no model / stale-forecast warning / registry sync never promotes a gate-failing model / anonymous POST-PUT-PATCH-DELETE → 405) |
| 3 | New endpoints: `/forecasts/`, `/forecasts/overview/`, `/models/`, `/health/` (DB + ML service + last runs; always HTTP 200), `/ingestion/runs/`, `/weather/summary/` (Open-Meteo credit; normal = earlier years), `/catalog/overview/`, `/dashboard/?city=` (7 commodities: latest, 7-day change, freshness, forecast; cached 5 min) | ✅ code + tests | same file; full Python suite **177 passed** (2026-12-03) |
| 4 | React app `frontend/` (Vite 8, React 19, TypeScript strict, Tailwind 4, React Router 8, TanStack Query 5, Recharts 3): 9 pages (Landing, Dashboard, Explorer, Analytics, Compare, Forecasting, AI Assistant placeholder, Data health, Admin overview); every number with source + observation date + freshness; forecasts styled apart (amber, dashed, "not an observed price"); honest no-model / not-forecast / stale states; every chart has a "Show as table" toggle; Urdu names in Nastaliq with `lang="ur"`; chart pages lazy-loaded (first load 117 kB gzip) | ✅ code + tests | Vitest + Testing Library + MSW (test-only fixtures): **12 passed**; `npm run lint` clean; `npm run build` (type-check) clean; CI job `frontend` added |
| 5 | Click-through on real data (all 9 pages) + ML-service-down check — **done by Claude on the owner's request (2026-12-11)** | ✅ | Playwright (Chromium) on Django + Vite against Supabase, desktop 1280 px and phone 390 px: console errors, failed API calls, horizontal overflow, screenshots. Found and fixed: (a) **Dashboard list showed Lahore sugar Rs 82.00 (2022-07-20) and wheat Rs 48.00 (2020-05-09) like today's prices** with a '0.0 %' change -> old prices now show 'from <date>' and the Stale status (rule 5, test); (b) reloading `/admin-overview` gave a 404: the dev proxy sent every path starting with `/admin` to Django -> proxy `/admin/` only (Sprint 7: Caddy must route `/admin/*`, not `/admin*`); (c) Compare and Admin tables overflowed a 390 px phone -> they scroll inside their card; (d) Admin model table said 'Trained to 2 Dec 2026' for the pretrained model -> 'pretrained'. ML service down (not started): Data health shows 'ML service unavailable — pages show the last stored forecasts', Forecasting and Dashboard still show the stored run 5. Assistant through the UI with the LLM: English forecast + 3-city comparison (desktop) and Urdu onion price (phone, right-to-left), all verified. Final walk **18 / 18 clean** | Vitest **19 passed** (test timeout 5 s -> 15 s: one test timed out while the servers ran), lint + build clean |
| 6 | **UI redesign from Google Stitch mock-ups (2026-12-10)**: prompt in `docs/STITCH_PROMPT.md`; the 21 Stitch screens were compared with the live app on real data and only the improvements adopted: phone/tablet Menu button (nav overflowed at 390 px); prices always 2 decimals, changes `▼ −8.8 %`; city as a full-width segmented control; right-aligned number columns, wide tables scroll on phones; Landing shows the real dashboard card (no preview if the API is down); Analytics adds the year-on-year list, seasonal bars diverge from 100, moving average dark blue (was amber = forecast); Compare series palette without amber/green/red; Forecasting adds a plain-language reliability section (from real MAE/MASE) and 1/2/4-week columns; Data health lists series that are behind first (+ filter), real source names, run-status pills. **Not adopted:** forecast ranges/band (API has no intervals — would be invented numbers), AI chat (Sprint 6). **Owner approved the new UI over the old (2026-12-10)** | ✅ | Vitest **16 passed** (4 new: menu, landing live preview, no preview on API error, data-health ordering); lint + build clean; before/after screenshots on real data, desktop 1280 px and phone 390 px |
| 7 | **Premium frontend redesign (2026-12-12, owner's brief)**: new type (Source Serif 4 titles + price figures, IBM Plex Sans UI), grouped sidebar shell, ledger-style stat grids, reworked price hero and forecast zone, every page restyled; `DESIGN.md` written and validated, `DESIGN-BRIEF.md` revision table added. Landing: dark hero with a lazy-loaded Three.js (React Three Fiber) "price field" — each furrow is a real AMIS weekly series (2 years, the Faisalabad market chosen automatically), forecast tips dashed amber; static SVG fallback without WebGL, no motion with reduced motion, on-demand rendering. **Model and provider names hidden in the UI**: assistant = "Zariya Assistant", forecasts credited to "Zariya forecast model, release of 4 Dec 2026"; server text scrubbed by `frontend/src/lib/brand.ts`; backend, API and integrations unchanged | ✅ code + tests | Vitest **24 passed** (5 new: name scrubbing, assistant and dashboard show no model/provider names, landing field fallback, segmented arrow keys); oxlint + `tsc -b` clean; `npm run build` ok (3D code is a separate lazy chunk, 244 kB gzip, loaded only on the landing); `@google/design.md lint` 0 errors. Playwright on real data, desktop 1440 px and phone 390 px, all 9 routes + menu + reduced motion; screenshots in `../.playwright-mcp/` (outside the repo) |

**Owner decision 2026-12-02 — where background jobs run:** for now (development) data collection stays on GitHub
Actions + the Supabase dispatcher; in the deployed app (Sprint 7) **all** background jobs, including data collection,
run on the app server (`run_scheduler`). Recorded in ADR-0011 (revision 2026-12-02).

## Sprint 6 checklist — AI Market Analyst (LangGraph), branch `sprint-6`

| # | Item | Status | Evidence |
|---|---|---|---|
| 1 | LangGraph `StateGraph` (`ai/graphs/analyst.py`): intake → understand (LLM structured output, keyword parser fallback) → resolve_entities (catalog names / Urdu names / aliases, clarification) → plan_tools → execute_tools → validate_evidence → generate_answer → verify_numbers (one rewrite) → format_response (template fallback) | ✅ | `ai/tests` |
| 2 | Six read-only tools over `ZariyaDataGateway` (latest price, history, statistics, compare markets, forecast, freshness); `DjangoServiceGateway` uses the same service functions as the REST API; `FixtureGateway` for tests | ✅ | `ai/tools/*`, `apps/assistant/gateway.py` |
| 3 | Django `POST /api/v1/assistant/query/` (own throttle `ASSISTANT_RATE`, default 10/minute) and `GET /api/v1/assistant/status/` | ✅ | `tests/test_assistant_api.py` |
| 4 | React page `/assistant`: question box, example questions, answer language (same as question / English / Urdu, Urdu right-to-left), observed prices and forecasts in separate cards (forecast = dashed amber, "an estimate, not an observed price"), source + date + freshness on every number, says when no AI model is connected, rate-limit message | ✅ | Vitest **18 passed** (3 new), lint + build clean |
| 5 | Evaluation set (16 cases, 11 evaluators: tool selection, entities, dates, no invented numbers, stale disclosure, actual vs forecast, missing-data honesty, language, required content, clarification, no over-claiming) | ✅ template mode | `uv run python -m ai.evaluations.run --no-llm` → **16 / 16**, every evaluator 100 % (2026-12-10) |
| 6 | **Review on real data (2026-12-10)**, Django endpoint against Supabase, 12 questions (English, Urdu script, Roman Urdu "tamatar ka rate multan", forecast, statistics, compare, freshness, off-topic). Fixed: (a) **every forecast answer failed the number check** because the model name `chronos3_small` and version `2026-12-04_be016995` contain digits → digits inside tool-result strings now count as data (regression test); (b) "basmati" was not recognised (catalog name "Rice Basmati …") → single words of catalog names are matched, ambiguous ones ask which is meant (tests); (c) freshness answer showed the raw code `open_meteo` | ✅ | AI + assistant API tests **64 passed** |
| 7 | **Answers written by an LLM: Groq `openai/gpt-oss-120b`** (owner added the key 2026-12-10) | ✅ | Chosen by evaluation, not by name: gpt-oss-120b 14/16 → 16/16 after fixes; gpt-oss-20b 14/16 (put forecast numbers in a sentence about actual prices); qwen3.8-27b not measurable (every call rate-limited). Groq free tier: 8,000 tokens/min, 1,000 requests/day (≈ 330 questions/day, ~3 calls each); over the limit the answer comes from templates. Fixes from the LLM runs: prompt v3 (prices with 2 decimals, dates '2 Dec 2026'); narrow/no-break spaces made plain; 'out_of_scope' from the model loses to a data intent the parser found; **forecast numbers outside the 'Forecast:' paragraph are rejected in code** (rule 9, was prompt-only); a model plan is completed for every city asked (model asked for Lahore only); source codes lower-cased ('AMIS' matched nothing); fixture and over-claim evaluator corrected. Real data via Django: 9 questions, all verified; the model's own '260' (= 2 × 129, 'will sugar double') was rejected and the template answered. First request after start ~35 s (catalog load + cold connections), then 5–6 s | `ai.evaluations.run` with the LLM **16 / 16** (`artifacts/evaluations/analyst_20261210T191939Z.json`); AI + assistant tests **69 passed** |
| 8 | LangSmith trace | ⏳ awaiting credentials | No `LANGSMITH_API_KEY`; tracing switches itself off, app runs normally |

Known limits (template mode): a commodity Zariya does not cover ("mango") gets "which commodity?" rather than "not covered" (the LLM understanding step names it); suggestion lists are alphabetical among commodities with data.

## Open decisions for you

1. **AMIS reuse terms:** the site says "All rights reserved" and publishes no reuse terms. Recommended: you email
   AMIS / Directorate of Agriculture (E&M) Punjab before any public or commercial launch. Collection for the MVP
   continues politely with attribution unless you say otherwise.
2. **Chicken:** no Punjab source with history was found; MVP shows PBS weekly retail chicken prices but **no chicken
   forecast**. OK?

## Environment baseline (observed 2026-11-26/27)

| Item | Observed | Implication |
|---|---|---|
| OS | Windows 11 Pro Education | Windows commands in all docs |
| Python | 3.11.6 (system); 3.12.14 (uv-managed) — project venv on 3.12 | ADR-0002 |
| uv / Git | 0.13.7 / 2.45.1 | |
| Node / npm | 24.19.0 / 12.0.2 | Frontend OK |
| Docker / Compose | 29.7.2 / v5.5.1 — daemon running since 2026-11-27 | `zariya-db-1` (postgres:17-alpine) healthy |
| Java | OpenJDK 21.0.9 (Android Studio JBR), `JAVA_HOME` set | Spark 4.3 supports Java 17/21/25 |
| `HADOOP_HOME` / winutils | not set | Possible Spark-on-Windows write issue (R6) |
| RAM / CPU / GPU / disk | 7.4 GB / 12 cores / none / 24.8 GB free | Selective services; CPU DL |

Dependency versions resolved on 2026-11-26 are listed in ADR-0002 / `uv.lock` (installed set) — later sprints add
service-specific pins. LLM integrations resolved 2026-11-27: `langchain-groq 1.2.1`, `langchain-openai 1.8.5`.

## Risk register

| # | Risk | Likelihood | Impact | Mitigation / fallback | Status |
|---|---|---|---|---|---|
| R1 | Primary source lacks history / restricts automation | Low (was Medium) | High | AMIS history to 2008 verified on spot checks | Mitigated |
| R2 | Short or irregular series limit horizons/DL | Medium | Medium | Coverage table; weekly aggregation; global model | Open |
| R3 | Unit/name/price-type inconsistency | High | High | Alias tables; AMIS units in names; wholesale vs retail separate | Open |
| R4 | Notebook round-trip latency | Medium | High | Headless runner; batched notebooks | Open |
| R5 | Limited RAM/disk, no GPU | High | Medium | Selective services; CPU torch; compressed raw (~0.6 GB) | Open |
| R6 | PySpark on Windows (winutils, JBR Java) | Medium | Low | Remediation steps; Docker Spark; time-box | Open |
| R7 | No LangSmith key; free LLM rate limits; open-model tool calling/Urdu quality | Medium | Medium | Deterministic routing + number verification; stub tests | Open |
| R8 | No VPS (confirmed) | Certain | Medium | Local production-like Compose + runbook | Accepted |
| R9 | Bleeding-edge library versions | Medium | Medium | Pin; verify; fall back one minor | Open (pandas 3 quirk already hit & fixed) |
| R10 | AMIS "All rights reserved", no reuse terms | Medium | High (at launch) | Attribution; polite collection; owner contacts AMIS | Open — owner decision |
| R11 | AMIS backfill ~29 h | Certain | Medium | Resumable job, newest first, overnight | Open |
| R12 | AMIS HTTP only (no TLS) | Certain | Low | Public data, no credentials; sha256 provenance | Accepted |
| R13 | No chicken history in Punjab sources | Certain | Medium | Retail display only; no chicken forecast in MVP | Open — owner decision |
| R14 | Commodity × city gaps (e.g. Lahore wheat/sugar on probes) | High | Medium | Forecast only pairs with sufficient coverage | Open |

## ADR-0015 checklist — forecast every commodity (owner 2026-12-12), branch `forecast-all-commodities`

| # | Item | Status | Evidence |
|---|---|---|---|
| 1 | ADR-0015 written; ADR-0012 §8 points to it; DECISIONS index | ✅ | `docs/decisions/ADR-0015-forecast-all-commodities.md` |
| 2 | Scope from the catalog: `Commodity.forecast_enabled` (Admin list-editable), migration `catalog 0003` turns it on where AMIS city-market prices exist; seed flags 41 commodities; view `v_forecast_scope` (`forecasts 0003`) for the ML service; `/commodities/` returns `forecast_enabled` + `group` | ✅ code + tests · ⏳ **migration not yet applied to Supabase** | Django tests |
| 3 | Seasons (`pipelines/forecasting/season.py`, leak-free) + season-aware serving gate: in-season coverage, `out_of_season` status, horizons cut at the season end | ✅ | `pipelines/tests/test_forecasting_season.py` (14 tests incl. a leakage test) |
| 4 | Per-series check: model folder `series_metrics.json` (MASE < 1, n ≥ 20 per series and horizon); old models without it serve the core 7 only | ✅ | ML service tests (`test_new_commodities_need_their_own_accuracy_check`) |
| 5 | ML service, Django store, overview (batched queries for ~120 rows), snapshot `scope.json`; dashboard keeps the core 7 | ✅ | pipelines + ML **133 passed**; Django **89 passed** |
| 6 | Notebooks 01 / 03 / 04b / 05 regenerated (05 writes `series_metrics.json` and `series_served_count`); `BRANCH = "forecast-all-commodities"` | ✅ code · ⏳ **owner runs them on Colab** | `notebooks/_build/build_ml_notebooks.py` |
| 7 | Frontend: picker + compare from `forecast_enabled`; forecasts page count from the API, search + group + "forecast shown" filters; "Out of season" pill (neutral grey); "—" for horizons not forecast, with the reason | ✅ | Vitest **27 passed**; oxlint + `tsc -b` clean; build ok |
| 8 | Assistant: Roman Urdu names for the new commodities in the seed (gobhi, bhindi, gajar, …); out-of-season answers state the months; evaluation cases E17 (gobhi forecast), E18 (okra out of season) | ✅ | `ai.evaluations.run --no-llm` **18 / 18**; AI + assistant tests 71 passed |
| 9 | Read-only gate preview on real data (as of 2026-12-12) | ✅ | 41 commodities, 123 series: **99 pass** the data gate (old rules: 93), 2 out of season (okra Faisalabad, ginger China Multan), 22 unavailable (mostly < 80 % coverage or no price since Aug); 14 seasonal series |
| 10 | Colab run → `publish_model.py` → every served series has MASE < 1 | ✅ | 01 / 03 / 04b / 05 on snapshot `2026-12-12_2bad52a5`; `chronos3_small` promoted; `publish_model.py` → forecast run 6: **77 served, 44 unavailable, 2 out of season, 0 failed**; 213 forecast points (h1 66, h2 75, h4 72), **0** with MASE ≥ 1 or n < 20 in `series_metrics.json` (checked 2026-12-12) |

## Detailed analysis (owner request 2026-12-12, same branch)

| # | Item | Status | Evidence |
|---|---|---|---|
| A1 | Shared helpers `zariya_common/analytics/insights.py` (percentile in 5 years, same month in every year, year x month table, weekly volatility; gaps never bridged) | ✅ | `packages/zariya_common/tests/test_analytics_insights.py` 6 passed |
| A2 | API `GET /analytics/insights/` and `GET /analytics/movers/` (one query per market) | ✅ | `tests/test_analytics_api.py` 16 passed (parity with the shared functions, spike + invalid rows excluded); live DB: Lahore movers 37 rows, ~12 s from the dev PC to Supabase; tomato insights ~7 s |
| A3 | Frontend: new **Movers** page (rises / falls per week, month, year; category filter; 52-week range bar; stale series listed but never counted as moves); Analytics page gains "Today's price in context", "<month> in every year", week-to-week volatility and a year x month heatmap | ✅ | vitest 29 passed; Playwright desktop 1440 + phone 390 (no horizontal overflow) |
| A4 | **Market report** page for farmers / investors (owner request 2026-12-12): crop calendar heatmap, growth vs risk scatter, long-run growth ranking, correlation grid; per commodity: storage returns by buying month, yearly range, drawdown, weekly move histogram, cities, AMIS min-max gap. Shared helpers in `insights.py`; market report cached in Django (LocMem) until new prices | ✅ | helpers 10 passed; API 18 passed; vitest 30 passed; live DB: Lahore report ~30 s first load, ~2 s cached; Playwright 1440 + 390 (no overflow) |
| A5 | Notebook 05 on snapshot `2026-12-12_2bad52a5`: **`chronos3_small` promoted** (MASE h1 0.900 / h2 0.878 / h4 0.830); per-series check passes h1 79, h2 89, h4 84 of 119 series; model uploaded to `exports/ml_runs/2026-12-12_2bad52a5/models.tar.gz` | ✅ published 2026-12-12 (forecast run 6, see item 10) | run `20261212T121344Z` |
| A6 | Forecasts page "How reliable is this forecast?" shows **this series'** walk-forward check (MASE and number of past forecasts per horizon, "Shown" / "Not shown" with the reason, a meter against "same as last week"); pooled figures under "Exact figures". `sync_model_registry` copies `series_metrics.json` into `ModelVersion.metadata` (no migration); API field `forecast.model.series_metrics` | ✅ | Django forecast tests 23 passed; vitest 31 passed; registry re-synced on the cloud DB 2026-12-12; cauliflower Lahore 0.88 / 0.85 / 0.77 (205 / 204 / 202 checks) |
| A7 | Notebooks **04f TiRex-2** (candidate, Apache-2.0) and **04e TimesFM 3.0** (benchmark only, non-commercial weights; never read by 05, `registry.promote` refuses it); 00 and 05 include 04f; every foundation notebook checks that series are forecast independently. `tirex-2` added to the `dl` group. No official "TiRex-3" exists (see ADR-0014 note) | ✅ 04e and 04f run on Colab 2026-12-12: both worse than chronos3_small (see ML_EXPERIMENTS); 05 not re-run | foundation tests 11 passed; local QUICK run of 04f (CPU, upload disabled): independence diff 0.0, MASE h1/h2/h4 0.887 / 0.820 / 0.707 on 3 folds (not conclusive); local QUICK run of 04e: independence diff 0.0, 0.867 / 0.803 / 0.690 on 3 folds, written as benchmark only |
| A8 | **80 % range on the forecasts** (owner request 2026-12-12): models with quantiles return [q10, q90] (`Forecaster.forecast_with_interval`); ML service fills `lower` / `upper`; Django stores `yhat_lower` / `yhat_upper` (migration `forecasts 0004`, nullable: point-only models keep none); API points carry `lower` / `upper` and the model carries `interval_coverage` (from `interval_coverage.json` next to the model - for `chronos3_small/2026-12-12_2bad52a5` taken from notebook 04b: h1 0.822, h2 0.810, h4 0.812; notebook 05 now writes it for every new winner). Forecast strip: "likely 96–108" under each price + a note on how often the range held; forecast chart: shaded range | ✅ | Python 315 passed; vitest 33 passed; cloud DB `forecasts 0004` applied 2026-12-12; registry re-synced; forecast run 8 (run 7 timed out on the ML warm-up, app kept run 6): 77 served / 46 not / 0 failed, all 213 points with a range, yhat always inside; median width 30 % / 42 % / 64 % of the forecast (h1 / h2 / h4) |
| A9 | **STL decomposition** on the Analytics page (owner request 2026-12-12): `insights.stl_decompose` (statsmodels STL, robust, `seasonal_deg=0` - halves the jaggedness of the seasonal part on real data), API `/analytics/decomposition/`, panel with trend / season strengths and three charts. `statsmodels` moved to the main dependencies (Django needs it; CI's Django tests install only main + dev) | ✅ | helpers 12 passed; API test; vitest 35 passed; live DB: tomato Lahore 261 weeks, trend 6 %, season ~50 % |
| A10 | Notebook **04g_chronos2_lora_v2** (owner request 2026-12-12): LoRA v2 = all in-scope series from 2015, one adapter per year (cutoffs = first fold of each year; each adapter scores only later folds - leak-free), loss on 8 steps, best checkpoint on the last 8 weeks before each cutoff (`validation_inputs`); compared on the same pairs with chronos3_small and zero-shot Chronos-2 from 04b, plus an average (diagnostic, not a candidate). In 00 and 05; 04d pinned to its own two variants | ✅ 04g run on Colab 2026-12-12 (T4): MASE 1.008 / 0.930 / 0.866 vs chronos3_small 0.900 / 0.878 / 0.830 - not better, 05 not re-run; 80 % range now calibrated (0.80 / 0.80 / 0.78) | finetune tests 12 passed; local QUICK run (CPU, upload disabled): 122 series trained, validation on 103 series, best step recorded |
| A11 | Chronos-3 fine-tuning checked 2026-12-13: not possible (chronos-forecasting 3.0.0 `Chronos3Pipeline.fit` raises NotImplementedError; model card: "coming soon"; no trustworthy third-party training code found). Instead notebook **04h_chronos3_correction**: Chronos-3 small + a global XGBoost per horizon TRAINED on our data to correct its median (stacking; `models/correction.py`; leak-free: each fold trains only on target weeks <= its refit date). Evaluation only - serving code is written only if it wins | ✅ run 2026-12-13 (local CPU, 382 s): **worse** than chronos3_small (MASE 0.913 / 0.912 / 0.887 vs 0.900 / 0.878 / 0.830) - not built into serving | correction tests 3 passed; local run `20261212T201450Z` |
| A12 | Notebook **04i_chronos3_small_lora** (owner request 2026-12-13, after reviewing a ChatGPT script): experimental LoRA (r 8 on q/k/v/o, 1.28 M of 156.9 M parameters, `peft`) on Chronos-3 small through the model's own training loss (`Chronos3Model.forward(future_target=...)`), own training loop (`models/chronos3_ft.py`); all series from 2015, yearly adapters, 8-week targets, best step on 8 held-out weeks (step 0 = untouched model). The ChatGPT script's approach (the forward loss) is right, but it trains one series, interpolates gaps, does full fine-tuning and an 80/20 split - not used as is. Evaluation only | ✅ code · ⏳ owner runs 04i on Colab (T4, ~45 min) | chronos3_ft tests 2 passed; 3-step LoRA probe on CPU: loss 56 → 36, forecasts change |

## Evidence log

| Date | Sprint | Evidence | Result |
|---|---|---|---|
| 2026-11-26 | S0 | `python scripts/check_env.py` (3.11.6) and under uv 3.12 | exit 0; 0 required missing |
| 2026-11-26 | S0 | `uv pip compile` of planned dependency set (3.12 / Windows) | resolved, no conflicts |
| 2026-11-26 | S0 | langsmith 0.16.2 wheel source scan | `LANGSMITH_TRACING/_API_KEY/_PROJECT/_ENDPOINT` present |
| 2026-11-26 | S0 | spark.apache.org/docs/latest (4.3.0) | "Spark runs on Java 17/21/25 … Python 3.11+" |
| 2026-11-27 | S1 | AMIS manual inspection (HTTP; HTTPS fails `WRONG_VERSION_NUMBER`; robots 404) | date form works; tomato history 2008-01-15 → 2026-11-26 |
| 2026-11-27 | S1 | PBS price page + `Annex_12.11.2026.xlsx` | Appendix-A retail, 17 cities, chicken included; parser 884 rows |
| 2026-11-27 | S1 | KP FMIS JSON endpoint | earliest 2025-06-05; daily wholesale+retail |
| 2026-11-27 | S1 | Open-Meteo robots.txt (api & archive-api) | `Disallow: /` → skipped in notebook |
| 2026-11-27 | S1 | doi.punjab.gov.pk/prices | info page only; app-based prices |
| 2026-11-27 | S1 | `uv run pytest` | 26 passed |
| 2026-11-27 | S1 | **Full run** `01_source_audit` 20261127T093418Z (owner) | success; coverage table §4; 2012 empty grid |
| 2026-11-27 | S2-prep | `uv run pytest` after processing + Django core (SQLite) | 53 passed |
| 2026-11-27 | S2-prep | Docker Desktop started; `docker compose up -d db`; migrate; seed ×2; `uv run pytest` on PostgreSQL 17.12 | healthy; idempotent seed; 53 passed |
| 2026-11-30 | S2 | Official notebooks 02/03/04 (`20261130T15…Z`) on cloud data | success; figures in Sprint 2 #12 |
| 2026-11-30 | S2 | Notebook 06 `20261130T164434Z` (driver 1 GB) | success, 93 s; equivalent outputs; PYSPARK_ETL_DECISION.md §5 |
| 2026-11-30 | S2 | `uv run pytest` | 75 passed |
| 2026-11-30 | S3 | Notebook 05 `20261130T172611Z` | success, 10 s; ADR-0012 evidence |
| 2026-11-30 | S3 | `uv run pytest` | 101 passed |
| 2026-11-30 | S3 | `scripts/check_analytics_parity.py` (cloud DB vs notebook 05) | ALL MATCH (5 series) |
| 2026-12-02 | S3 | Owner review of Sprint 3; `uv run pytest` | approved (ADR-0012 §8 revised); 103 passed |
| 2026-12-02 | S4 | Owner decision on weather; live Open-Meteo request (Lahore, 15 days) | use it (ADR-0013); HTTP 200, format as documented |
| 2026-12-02 | S4 | `uv run pytest` after weather ingestion | 121 passed |
| 2026-12-02 | S4 | Weather backfill run #33 (cloud) + read-only DB check | success; 3 × 6,910 days 2008-01-01 → 2026-12-01; 0 rejected |
| 2026-12-02 | S3 | Read-only cloud DB query: `IngestionRun` mode `reprocess` + per-commodity row counts | run #18 partial (2,025 pages, 56,728 inserted); 34 Tier A commodities cover 2025-01-22 → 2026-12-02 only |
| 2026-11-27 | S1 | Smoke run `01_source_audit_SMOKE` (2 probe + 2 recent dates) in `artifacts/notebook_runs/01_source_audit_SMOKE/20261126T201401Z/` | success, 140 s, 28 requests, 0 AMIS page errors |
| 2026-12-10 | S5 | UI redesign (Stitch) checked on real data via Django + Vite dev | 16 frontend tests pass; observed Supabase `EMAXCONNSESSION` (session pooler pool_size 15) when several pages loaded at once — note for Sprint 7 deployment; a forecast run `running` at 13:24 returned an empty model name (UI now guards it) |
| 2026-12-12 | S5 | Premium redesign checked on real data via Django + Vite dev (Playwright) | 24 frontend tests pass; build ok; landing field takes ~40 s–2 min to fill locally because the two-year compare query to Supabase is slow (shows flat field + loading caption meanwhile) |
