# Operations guide — running Zariya's data pipeline (local development)

All commands run from the repository root `C:\Users\<you>\Dev\ZariyaAI\Zariya` in PowerShell (CMD is the same
unless noted). `M` below means `uv run python backend/django_core/manage.py`.

## 0. Where things run (since 2026-11-28, ADR-0011)

| Part | Where |
|---|---|
| Database | **Supabase** PostgreSQL 17 (Sydney, `ap-southeast-2`), via the Session pooler, TLS required |
| Raw zone | **Supabase Storage** bucket `zariya-raw` (private), content-addressed keys `raw/<source>/<sha[:2]>/<sha>.gz` |
| History download + daily updates | **GitHub Actions**: `ingest-backfill.yml` (every 6 h until done, resumable), `ingest-daily.yml` (07:30 + 19:00 PKT AMIS; Fri/Sat 18:00 PKT PBS) |
| Tests | GitHub Actions `ci.yml` on every push (PostgreSQL service container); locally `uv run pytest` uses SQLite |
| **Scheduler** | **Supabase `pg_cron`** → `pg_net` → GitHub API `workflow_dispatch` of `ingest-daily.yml` at 07:30 + 19:00 PKT (`deployment/supabase/scheduler.sql`). Used because GitHub's own schedule/push triggers do not fire for this repo (2026-11-29/30). Token: fine-grained PAT (Actions read/write, ZariyaAI only) in **Supabase Vault** `github_dispatch_token`; re-apply or rotate with `uv run python deployment/supabase/apply_scheduler.py [--test]` after updating `GITHUB_DISPATCH_TOKEN` in `.env`. Jobs: `select * from cron.job;` · history: `select * from cron.job_run_details order by start_time desc limit 10;` |

Your PC is no longer needed for data collection. Watch runs at **GitHub → Actions**; start one manually with
**Run workflow**. Secrets live in **Settings → Secrets and variables → Actions** (never in Git).
Local commands below now talk to the cloud database when `.env` has the Supabase `POSTGRES_*` values and
`RAW_STORE_BACKEND=s3`. The local Docker database is optional (offline development only).

## 0b. Local database (optional, offline development)

```powershell
docker compose up -d db        # start PostgreSQL (Docker Desktop must be running)
docker compose ps              # STATUS must show "(healthy)"
```
Data lives in the Docker volume `zariya_pgdata`; stopping the container does not delete it.

## 1. How data flows (in plain words)

1. **Fetch** — the polite HTTP client asks AMIS/PBS for a page (≥ 5 s between requests, honest User-Agent).
2. **Raw copy** — the exact bytes are saved under `data/raw/<source>/…` (gzip, read-only, with a `.meta.json`)
   and registered in the database as a `RawFetch`. This is our evidence of what the source said, and when.
3. **Parse** — the page is turned into rows; an AMIS page whose date differs from the requested date is rejected.
4. **Standardise** — names are matched to the catalog via aliases; prices converted to PKR/kg where valid.
   Names without an alias are skipped and listed once per run ("unmapped").
5. **Validate** — 7 rules; invalid rows are logged as issues, never loaded; suspect rows are loaded with a flag.
6. **Load** — one row per (source, commodity, market, price type, date, unit). Re-running changes nothing;
   a changed value from a newer fetch is stored as a revision.

## 2. Everyday commands

| Task | Command |
|---|---|
| Update AMIS (last 3 days, ~1 min) | `M ingest_amis --mode incremental` |
| Update PBS (latest weekly file) | `M ingest_pbs` |
| Freshness per source | `M freshness_report` |
| Freshness per series | `M freshness_report --series` |
| History download (resumable) | `M ingest_amis --mode backfill --start 2008-01-01 --end 2018-12-31` |
| Only some markets | add `--markets lahore_amis,multan_amis` |
| Re-download pages already loaded | add `--refetch` (rarely needed) |
| Weather, last 14 days (Open-Meteo, ADR-0013) | `M ingest_weather --mode incremental` |
| Weather history 2008 → yesterday (~57 requests, a few minutes; safe to repeat) | `M ingest_weather --mode backfill` |
| Reload catalog seed (safe to repeat) | `M load_catalog_seed` |
| Show schedule | `M run_scheduler --list` |

**Long history downloads in the background** (keeps running if the terminal closes):

```powershell
$env:PYTHONUNBUFFERED = "1"
Start-Process -FilePath uv -ArgumentList "run","--no-sync","python","backend/django_core/manage.py","ingest_amis","--mode","backfill","--start","2008-01-01","--end","2018-12-31" -WindowStyle Hidden -RedirectStandardOutput logs\backfill_B.out.log -RedirectStandardError logs\backfill_B.log
Get-Content logs\backfill_B.log -Tail 3          # progress
```
Stop it with Task Manager (or `Stop-Process -Id <pid>`); re-running the same command resumes where it stopped.

**Keep the PC awake during long downloads.** Windows sleep stops both Docker and the download (seen 2026-11-27 23:57).
Sleep-on-charger was disabled on 2026-11-28 (`powercfg /change standby-timeout-ac 0`). Restore it afterwards with
`powercfg /change standby-timeout-ac 15`. After any sleep/restart: start Docker Desktop, `docker compose up -d db`, then
re-run the same backfill command — it resumes, and the interrupted run is closed automatically as `partial`.

## 3. The scheduler (automatic updates)

Set `SCHEDULER_ENABLED=true` in `.env`, then `M run_scheduler` (foreground; Ctrl+C stops). Default times (PKT):
AMIS 19:00 and 07:30 daily; PBS 18:00 Friday + Saturday. Change them with `SCHEDULE_*_CRON` in `.env` (use day
names like `fri,sat`). If a job is already running (e.g. a backfill), the scheduled run is skipped safely.

## 4. Where to look when something goes wrong

| Symptom | Where | Usual cause / action |
|---|---|---|
| A run failed | Django Admin → Ingestion runs (`M createsuperuser` once, `M runserver`, open http://127.0.0.1:8000/admin/) | `error_summary` explains; network errors → re-run later |
| "stopped after N consecutive failures" | same | AMIS down or blocking → wait; never lower the request delay |
| `AmisDateMismatch` issues | Ingestion issues | AMIS returned another date's page → not loaded (by design) |
| Many `unmapped_commodity` | Ingestion issues / notebook 03 | a needed name has no alias → add it in Admin → Commodity aliases |
| Connection hangs to the DB | `.env` | `POSTGRES_HOST` must be `127.0.0.1` (not `localhost`) on Windows |
| "job … is already running" | — | another run holds the lock; wait for it |
| Freshness `delayed` / `stale` | `M freshness_report` | source not publishing or our jobs not running |

## 5. Backups (local)

```powershell
docker compose exec -T db pg_dump -U zariya -d zariya -Fc > backups\zariya_$(Get-Date -Format yyyyMMdd).dump
```
The raw zone `data/raw/` is the provenance archive — copy it together with database dumps.

## 6. Running the web app locally (Sprint 5)

Three processes, each in its own terminal, all from the repo root (`C:\Users\muham\Dev\ZariyaAI\Zariya`).
They read the same `.env` (Supabase). The commands are the same in PowerShell and CMD.

**Once, after pulling these changes** — install the new groups and create the forecast tables and the two read-only
views on Supabase:
```
uv sync --group api --group ml
uv run python backend/django_core/manage.py migrate
```

| Terminal | Command | Check |
|---|---|---|
| 1 — Django API | `uv run python backend/django_core/manage.py runserver` | http://127.0.0.1:8000/api/v1/health/ |
| 2 — ML service | `uv run uvicorn app.main:create_app_from_env --factory --app-dir backend/fastapi_ml --port 8001` | http://127.0.0.1:8001/health |
| 3 — React app | `cd frontend`, then `npm install` (first time only) and `npm run dev` | http://127.0.0.1:5173 |

The React dev server forwards `/api` and `/admin` to Django, so only port 5173 is needed in the browser.

**Forecasts.** Nothing is forecast until a model has passed the promotion gate (Colab notebooks → `artifacts/models/`).
After that:
```
uv run python backend/django_core/manage.py sync_model_registry      # mirror the registry into the DB
uv run python backend/django_core/manage.py regenerate_forecasts     # needs terminal 2 running
```
`regenerate_forecasts` never crashes because of the ML service: if it is down, the run is stored as `failed` and the
pages keep showing the last good forecasts. The scheduler runs it daily at 20:00 PKT (`SCHEDULE_FORECASTS_CRON`).

**Settings (.env):** `FASTAPI_ML_BASE_URL` (Django → ML service; `localhost` is pinned to `127.0.0.1`),
`FASTAPI_ML_INTERNAL_TOKEN` (shared secret; empty = no check, dev only), `ZARIYA_MODEL_DIR` (default
`artifacts/models`), `POSTGRES_ML_READONLY_ENABLED=true` once `deployment/supabase/readonly_role.sql` has been run
(the ML service then connects with the read-only role instead of the main user).

## 7. Training the forecasting models on Google Colab (Sprint 4, ADR-0014)

Colab never touches the database: data goes in as a verified snapshot and results come back through the PRIVATE
bucket. Claude can do steps 1, 2 and 4 from this PC; only step 3 happens in your browser.

**1. Dataset snapshot** (reads Supabase, ~1 minute) and upload as `latest`:
```
uv run python backend/django_core/manage.py export_ml_dataset
uv run python scripts/cloud_results.py upload <id> --prefix exports/ml --paths data/ml_snapshots/<id>
uv run python scripts/cloud_results.py upload latest --prefix exports/ml --paths data/ml_snapshots/<id>
```
(`<id>` = the `SNAPSHOT_ID=` line. Once the code is on `main`, the workflow "ML - dataset snapshot for Colab" does it.)

**2. Code on GitHub** — Colab clones the branch named in the first cell (`BRANCH`; `sprint-4` until merged).

**3. In Colab — one notebook:** open
`https://colab.research.google.com/github/SaadInnovates/ZariyaAI/blob/sprint-4/notebooks/machine_learning/00_run_all_on_colab.ipynb`
- *Runtime → Change runtime type → T4 GPU*
- once: Colab Secrets (key icon) `RAW_S3_ENDPOINT`, `RAW_S3_REGION`, `RAW_S3_BUCKET`, `RAW_S3_ACCESS_KEY_ID`,
  `RAW_S3_SECRET_ACCESS_KEY` (values from `.env`), *Notebook access* ON
- *Runtime → Run all* (the first cell uses `BRANCH = "sprint-4"`; switch it to `main` after the merge) (if it restarts for the new pandas: Run all again)

It runs notebooks 01 → 04, 04b (Chronos), 04c (TimesFM) → 05 (about 40–70 min; 04b/04c download ~2 GB of pretrained
weights from Hugging Face) and prints `ALL DONE`. After **each** notebook its results and its
executed copy go to `exports/ml_runs/<snapshot id>/`, and notebook 05 also uploads the promoted model.
**If Colab disconnects:** open the notebook again and *Run all* — notebooks already finished for this snapshot are
skipped (resume); once one notebook runs, every later one runs too (so 05 re-compares with the new results);
`FORCE = True` reruns everything. QUICK results are stored apart (`…-quick`) and never count as a
finished full run. Notebooks 01–05 can also be opened and run one by one.

**4. Back on the PC — one command** (downloads the model and executed notebooks, syncs the registry, starts the ML
service for a moment and regenerates all forecasts):
```
uv run --group api --group ml --group dl python scripts/publish_model.py
```
Do not commit executed ML notebooks, `data/ml_snapshots/` or `artifacts/models/` (rule 10).

**ADR-0015 re-run (all forecast-enabled commodities, 2026-12-12):** first apply the migrations
(`uv run python backend/django_core/manage.py migrate`), then step 1 (the snapshot now holds `scope.json` with every
forecast-enabled commodity). Push the branch `forecast-all-commodities` (the notebooks' `BRANCH`). In Colab open and run
**one at a time** `01_dataset_and_baselines` → `03_xgboost_global` → `04b_chronos_zero_shot` →
`05_model_comparison_and_selection` from
`https://colab.research.google.com/github/SaadInnovates/ZariyaAI/blob/forecast-all-commodities/notebooks/machine_learning/<name>.ipynb`
(not `00_run_all`). Then step 4. Notebook 05 saves `series_metrics.json` next to the model; the app serves a horizon
of a series only where that file says MASE < 1 over at least 20 past forecasts. To take a commodity out of (or into)
the forecast scope: Django Admin → Commodities → "Forecast enabled".

Smoke test without Colab: `ZARIYA_ML_QUICK=1` (or `QUICK = True`) runs the same pipeline on the last 3 folds with
tiny models in ~2 minutes; it never promotes a model.
