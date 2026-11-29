# Progress — Zariya MVP

Legend: ✅ done (with evidence) · 🟡 in progress · ⏳ pending · 🧪 mocked/fixture only · ⛔ blocked · ➖ skipped (documented)

Last updated: **2026-11-27 (Day 2)** — Sprint 1 ✅ complete (full notebook run verified); Sprint 2 groundwork done in parallel; **awaiting your review + open decisions**.

## Delivery tracker (18 + 3 days)

| Day | Date | Planned | Status | Notes |
|---|---|---|---|---|
| 1 | Thu 26 Nov | S0 Initialisation | ✅ | Approved by owner 2026-11-27 |
| 2 | Fri 27 Nov | S1 Source feasibility | ✅ | Full audit run verified; S2 groundwork (processing, Django core, compose) done in parallel |
| 3 | Sat 28 Nov | S1 → S2 start | ⏳ | **Checkpoint: MVP source decided (ADR-0008)** |
| 4 | Sun 29 Nov | S2 ETL | ⏳ | AMIS backfill phase A overnight |
| 5 | Mon 30 Nov | S2 ETL + PySpark | ⏳ | |
| 6 | Tue 1 Dec | S2 done · S3 · S5 start | ⏳ | **Checkpoint: data in Postgres** |
| 7 | Wed 2 Dec | S3 · S5 | ⏳ | |
| 8 | Thu 3 Dec | S3 done · S4 · S5 | ⏳ | **Checkpoint: horizons decided** |
| 9 | Fri 4 Dec | S4 · S5 | ⏳ | |
| 10 | Sat 5 Dec | S4 · S5 · S6 prep | ⏳ | |
| 11 | Sun 6 Dec | S4 done · S5 | ⏳ | **Checkpoint: FastAPI serves selected model** |
| 12 | Mon 7 Dec | S5 · S6 | ⏳ | |
| 13 | Tue 8 Dec | S5 done · S6 | ⏳ | **Checkpoint: app on real data** |
| 14 | Wed 9 Dec | S6 | ⏳ | |
| 15 | Thu 10 Dec | S6 done | ⏳ | **Checkpoint: assistant on real tools** |
| 16 | Fri 11 Dec | S7 | ⏳ | |
| 17 | Sat 12 Dec | S7 | ⏳ | |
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
| 7 | **AMIS backfill phase A** 2019-01-01 → 2026-11-26 (8,661 pages) | 🟡 running (restarted) | 1st run (23:14) crashed at 23:50 after 328 pages / 1,349 rows on an unhandled `ChunkedEncodingError` (AMIS dropped a connection mid-body) → fixed: client retries it, job treats any network error on a page as a failed page; 3 regression tests. Resumed 23:51 PKT; **stopped again at 23:57:50 when Windows went to sleep** (Event 42; Docker stopped too) after 417 pages. Fixes: owner approved `powercfg /change standby-timeout-ac 0` (2026-11-28 09:28); jobs now auto-close runs left 'running' by a dead process (test added). Resumed 2026-11-28 09:28 PKT, log `logs/backfill_A_20261128_092859.log` |
| 8 | Notebooks 02, 03, 04 (generated from `notebooks/_build/build_de_notebooks.py`) | ✅ built, 🧪 smoke-run on partial data | runs `2026112718…Z` succeeded; **official runs after phase A** |
| 9 | Notebook 06 PySpark experiment | 🟡 preliminary run ✅ (official after phase A) | run `20261128T053545Z`: Pandas ≡ PySpark (341 rows, 0 diffs); Pandas 0.23 s vs Spark 2.9 s + 38.7 s start-up, ~1.3 GB JVM; Parquet write blocked by Windows winutils (documented). Android JBR lacked `jdk.incubator.vector` → Temurin 21 ZIP (sha256-verified) via `SPARK_JAVA_HOME` (owner approved). See PYSPARK_ETL_DECISION.md |
| 10 | ADR-0004 accepted; ADR-0010 natural key & revisions | ✅ | docs/decisions |
| 11 | Test suite | ✅ | 67 passed on PostgreSQL |
| 12 | Official notebook runs (02, 03, 04, 06) + review | ⏳ | after phase A |
| 13 | Backfill phase B — **weekly sample** 2008-01-01 → 2018-12-26 (`--step-days 7`, ~1,700 pages, ~2.5 h) per ADR-0011 | ⏳ | chained after phase A (+ retry of failed pages); then official notebooks run automatically (`scripts/run_official_notebooks.ps1`) |
| 14 | `docs/OPERATIONS.md` (how to run/monitor/troubleshoot ingestion) | ✅ | linked from README + CLAUDE.md |


## Open decisions for you

1. **Open-Meteo (P1 weather):** its API hosts' robots.txt says `Disallow: /`, while its terms offer the free API for
   non-commercial programmatic use. Allow a documented per-source exemption ("official API within its terms"), or
   skip weather features? (Not needed before Sprint 4.)
2. **AMIS reuse terms:** the site says "All rights reserved" and publishes no reuse terms. Recommended: you email
   AMIS / Directorate of Agriculture (E&M) Punjab before any public or commercial launch. Collection for the MVP
   continues politely with attribution unless you say otherwise.
3. **AMIS backfill runs (Sprint 2):** ~29 h of polite requests in total; phase A (2019→today) ≈ 12 h overnight.
   Is it OK to leave your PC on overnight for this?
4. **Chicken:** no Punjab source with history was found; MVP shows PBS weekly retail chicken prices but **no chicken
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
| 2026-11-27 | S1 | Smoke run `01_source_audit_SMOKE` (2 probe + 2 recent dates) in `artifacts/notebook_runs/01_source_audit_SMOKE/20261126T201401Z/` | success, 140 s, 28 requests, 0 AMIS page errors |
