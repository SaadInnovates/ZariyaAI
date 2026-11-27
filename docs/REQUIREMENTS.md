# Requirements — Zariya MVP

Priority: **P0** must deliver · **P1** when time permits · **P2** stretch.
Status values are tracked in [PROGRESS.md](PROGRESS.md); this file defines *what* and *how we verify it*.

## 1. Functional requirements

### Data engineering (DE)

| ID | Requirement | Priority | Verification |
|---|---|---|---|
| DE-01 | Audit candidate sources (AMIS, PBS, Qeemat Punjab, KP FMIS, Open-Meteo): data, frequency, history, access method, terms, limitations | P0 | `DATA_SOURCES.md` filled from executed `01_source_audit.ipynb` |
| DE-02 | At least one verified agricultural price source, or a documented official historical file import | P0 | Real sample in `data/raw` with metadata; audit evidence |
| DE-03 | Source adapter interface so new providers plug in without rewriting ingestion | P0 | Unit test with a fake adapter |
| DE-04 | Immutable raw storage with fetch metadata and content hash, separate from cleaned data | P0 | Test: re-fetch writes new file, never overwrites |
| DE-05 | Historical backfill to the extent the source genuinely provides | P0 | Notebook 02 record counts and date coverage |
| DE-06 | Incremental ingestion on a schedule matching the source's real publication frequency | P0 | Scheduler run logs over ≥ 2 runs |
| DE-07 | Idempotent loading: re-running ingestion creates no duplicates | P0 | Test: run twice → identical row counts |
| DE-08 | Validation: types, ranges, min ≤ avg ≤ max, required fields, suspicious jumps flagged | P0 | Unit tests + quality report |
| DE-09 | Standardisation: commodity names, units, cities, markets (alias tables in DB) | P0 | Unit tests on mapping; unmapped values reported, not dropped silently |
| DE-10 | Wholesale and retail kept as distinct price types | P0 | Schema constraint + test |
| DE-11 | Provenance per observation (source, raw file, fetch time, publication date if available) | P0 | DB fields populated; API exposes source + date |
| DE-12 | Ingestion logs, error capture, retries with backoff | P0 | `IngestionRun` rows incl. failures |
| DE-13 | Freshness status per source/series: Fresh / Delayed / Stale / Source unavailable, thresholds per source | P0 | Unit tests on threshold logic; Data Health page |
| DE-14 | Revision history when a source changes a previously published value | P1 | Test with a modified re-fetch |
| DE-15 | Weather features from Open-Meteo | P1 | Feature table + documented join |
| DE-16 | Local PySpark ETL experiment comparing outputs with Pandas | P0 (notebook) | Executed `06_pyspark_etl_experiment.ipynb` or documented blocker |
| DE-17 | Production Spark ETL | P2 | Only with measured justification |

### Analytics (AN)

| ID | Requirement | Priority | Verification |
|---|---|---|---|
| AN-01 | Latest available price per commodity/market with observation date and source | P0 | API test |
| AN-02 | Historical series with min/max/avg per period | P0 | API test |
| AN-03 | Daily/weekly/monthly aggregation, % change, moving averages | P0 | Unit tests vs hand-computed values |
| AN-04 | Seasonality view (e.g. month-of-year profile) | P0 | EDA notebook + API |
| AN-05 | City-wise, mandi-wise and commodity-wise comparisons | P0 | API test |

### Machine learning (ML)

| ID | Requirement | Priority | Verification |
|---|---|---|---|
| ML-01 | Forecasting data audit: frequency, length, gaps, feasible horizons | P0 | Executed ML notebook 01 |
| ML-02 | Chronological splits + walk-forward validation; scalers fit on train only | P0 | Code review + leakage tests |
| ML-03 | Baselines: naive, seasonal naive, moving average | P0 | Metrics in `artifacts/metrics` |
| ML-04 | ≥ 1 statistical model (ARIMA/SARIMA/ETS as data supports) | P0 | Executed notebook 03 |
| ML-05 | ≥ 1 traditional ML model (XGBoost preferred; LightGBM optional) | P0 | Executed notebook 04 |
| ML-06 | ≥ 1 genuinely executed DL experiment (LSTM or GRU) | P0 | Executed notebook 05 |
| ML-07 | Metrics: MAE, RMSE, sMAPE/MASE, by horizon; actual-vs-predicted plots | P0 | Comparison notebook 08 |
| ML-08 | Versioned model artifacts with metadata (params, data version, period, metrics, date) | P0 | Registry JSON + DB row |
| ML-09 | Guarded promotion: a candidate replaces production only if it passes the gate | P0 (gate) / P1 (automation) | Unit test of gate logic |
| ML-10 | Prediction intervals | P1 | Interval coverage reported |
| ML-11 | LSTM vs GRU comparison | P1 | Notebook 05 |
| ML-12 | Weekly scheduled candidate retraining, skipped when no meaningful new data | P1 | Scheduler logs |
| ML-13 | TCN / N-HiTS / TFT experiments | P2 | Only if data supports |

### Application (APP)

| ID | Requirement | Priority | Verification |
|---|---|---|---|
| APP-01 | Django REST API: commodities, markets, sources, prices, analytics, freshness, ingestion runs, forecasts, model metadata | P0 | API integration tests |
| APP-02 | FastAPI: health, model metadata, forecast endpoint with structured response | P0 | FastAPI tests |
| APP-03 | Django ↔ FastAPI over internal HTTP; ML failures degrade gracefully | P0 | Test with FastAPI down |
| APP-04 | React pages: Landing, Dashboard, Commodity Explorer, Price Analytics, Market Comparison, Forecasting, AI Assistant, Data Health, Administration | P0 (Admin via Django admin + summary page) | Component tests + smoke test |
| APP-05 | Loading, error and empty states; responsive layout; accessible (WCAG 2.1 AA target) | P0 | Component tests, manual check |
| APP-06 | No fake live data; demo data explicitly labelled | P0 | Review + UI badge |
| APP-07 | Authentication for admin/staff functions | P0 | Test: anonymous cannot mutate |

### Generative AI (AI)

| ID | Requirement | Priority | Verification |
|---|---|---|---|
| AI-01 | One LangGraph StateGraph AI Market Analyst with typed state | P0 | Graph unit tests |
| AI-02 | Tools: `get_latest_price`, `get_price_history`, `get_price_statistics`, `compare_markets`, `get_forecast`, `get_data_freshness` — backed by real services | P0 | Tool tests with fixtures, then real services |
| AI-03 | Grounding: numbers only from tool results; missing evidence stated; stale data disclosed; actual vs predicted distinguished | P0 | LangSmith evaluation set |
| AI-04 | English and Urdu responses | P0 | Evaluation cases in both languages |
| AI-05 | LangSmith tracing configurable via env; app runs without credentials | P0 | Test with tracing disabled; real trace when key provided |
| AI-06 | Evaluation dataset + runs in LangSmith | P0 (dataset) | `LANGSMITH_EVALUATION.md` results |
| AI-07 | Daily/weekly AI market summary | P1 | Generated from real data only |
| AI-08 | RAG over agricultural reports | P2 | Only with real citable documents |

### Operations (OPS)

| ID | Requirement | Priority | Verification |
|---|---|---|---|
| OPS-01 | Scheduled jobs: ingestion, ETL, validation, forecast regeneration, (retraining), monitoring | P0 (ingest+forecast) | Job run logs |
| OPS-02 | Job status inspectable (DB + Data Health page) | P0 | UI + API |
| OPS-03 | Docker Compose: frontend, Django, FastAPI, PostgreSQL, worker(s), scheduler | P0 | `docker compose up` + health checks |
| OPS-04 | Health checks, persistent volumes, logging, backups/restore guidance | P0 | `DEPLOYMENT.md` + restore drill |
| OPS-05 | Deployment attempt on a Linux VPS | P0 (attempt) | Real URL or documented blocker |
| OPS-06 | CI with GitHub Actions (tests + lint) | P1 | Green workflow run |

## 2. Non-functional requirements

| ID | Requirement |
|---|---|
| NFR-01 | **Correctness over speed**: no fabricated values anywhere in the stack |
| NFR-02 | **Politeness**: rate-limit requests per source host, identify with a User-Agent, honour terms/robots |
| NFR-03 | **Performance**: dashboard API responses < 1 s for typical queries on the VPS; forecasts are precomputed daily |
| NFR-04 | **Resilience**: source outage, ML service outage or LLM outage must not crash the app; UI shows a clear state |
| NFR-05 | **Security**: secrets in env vars; least-privilege DB role for FastAPI; Django security settings in production |
| NFR-06 | **Cost**: runs on a single budget VPS; paid services (LLM, LangSmith) are optional and configurable |
| NFR-07 | **Maintainability**: modular code, type hints, tests for critical paths, ADRs for significant decisions |
| NFR-08 | **Portability**: Windows development without WSL-only tooling; Linux containers in production |
| NFR-09 | **Reproducibility**: notebooks run top-to-bottom; data versions and run summaries recorded |
| NFR-10 | **Accessibility**: WCAG 2.1 AA target for the web app |
| NFR-11 | **Localisation**: dates shown in PKT; prices in PKR with explicit unit |
