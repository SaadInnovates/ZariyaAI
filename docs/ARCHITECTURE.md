# Architecture — Zariya MVP

Status: **Draft v0.1 (Sprint 0, 2026-11-26).** Contracts marked *draft* are finalised in the sprint noted.
Significant decisions are recorded as ADRs in [`decisions/`](decisions/) and indexed in [DECISIONS.md](DECISIONS.md).

## 1. System context

```mermaid
flowchart LR
    U[User browser] -->|HTTPS| RP[Reverse proxy<br/>Caddy - Sprint 7]
    RP -->|static files| FE[React SPA<br/>Vite build]
    RP -->|/api/v1, /admin| DJ[Django + DRF<br/>primary backend]
    DJ -->|internal HTTP + token| ML[FastAPI ML service]
    DJ -->|ORM read/write| PG[(PostgreSQL)]
    ML -->|read-only role| PG
    ML -->|load| ART[(artifacts/models<br/>volume)]
    DJ -.->|in-process| AG[LangGraph<br/>AI Market Analyst]
    AG -->|LLM API| LLM[Open-weight LLM<br/>Groq / OpenRouter]
    AG -.->|traces, optional| LS[LangSmith]
    SCH[Scheduler / ingest worker<br/>Django image] -->|management commands| PG
    SCH -->|adapters| SRC[Public sources<br/>AMIS wholesale, PBS retail]
    SCH -->|immutable files| RAW[(data/raw volume)]
    SCH -->|regenerate forecasts via Django service| ML
    TR[Training worker<br/>ML image, P1] -->|candidate models| ART
```

The React app talks **only** to Django. FastAPI is never exposed publicly.

## 2. Service boundaries

| Component | Owns | Does NOT own |
|---|---|---|
| **Django + DRF** (`backend/django_core`) | DB schema & migrations (single migration owner), auth/users, admin, catalog (commodities, aliases, units, cities, markets, sources), price observations, analytics queries, freshness computation, ingestion/job logs, model-version metadata, stored forecasts, assistant endpoint | Model training or inference code |
| **FastAPI ML** (`backend/fastapi_ml`) | Loading the production model artifact, inference, forecast computation, model health/metadata endpoints | Business tables, users, writes to price data |
| **Pipelines** (`pipelines/`) | Framework-free Pandas functions: source adapters, parsing, validation, standardisation, dedup; forecasting/retraining job logic | Database schema (loading is done through Django management commands) |
| **Shared package** (`packages/zariya_common`) | Config loading, shared Pydantic schemas (e.g. forecast request/response), small utilities (hashing, dates, units) | Anything service-specific |
| **AI** (`ai/`) | LangGraph graph, nodes, tool definitions, prompts, evaluation datasets | Data access logic — tools call a `ZariyaDataGateway` interface |
| **Notebooks** (`notebooks/`) | Exploration, validation, experiments, evidence | Production runtime; they import reusable code from `pipelines/` and `packages/` |
| **React** (`frontend/`) | Presentation, routing, client-side state, charts | Business logic or calculations of record |

Rule: one piece of business logic lives in exactly one place. Example: freshness thresholds are computed in
Django; the frontend and the AI tools *read* the computed status.

## 3. Data flow (ETL)

```mermaid
flowchart LR
    A[Extract<br/>source adapter] --> B[Raw zone<br/>data/raw immutable + .meta.json + sha256]
    B --> C[Parse<br/>to tabular interim]
    C --> D[Validate<br/>schema, ranges, min<=avg<=max]
    D --> E[Standardise<br/>commodity/unit/city/market aliases, price type]
    E --> F[Deduplicate + upsert<br/>natural key, revision check]
    F --> G[(PostgreSQL<br/>price_observation)]
    D -->|rejects| Q[(quality issues<br/>logged, not dropped silently)]
    G --> H[Freshness<br/>per source and series]
```

### 3.1 Storage zones

| Zone | Location | Mutability | Format |
|---|---|---|---|
| Raw | `data/raw/<source>/<YYYY>/<MM>/<DD>/<fetch_ts>_<sha8>.<ext>` + `.meta.json` | Immutable (write-once) | Exactly as returned (HTML/CSV/XLSX/PDF/JSON) |
| Interim | `data/interim/<source>/...parquet` | Re-creatable | Parsed, typed, not yet standardised |
| Processed | `data/processed/...parquet` | Re-creatable | Standardised, validated (notebooks/ML exports) |
| Database | PostgreSQL | Upserts with revision tracking | Canonical cleaned observations |
| External | `data/external/` | Re-creatable | Weather and other enrichment |

`.meta.json` records: source id, URL/request parameters, fetch timestamp (UTC), HTTP status, content type,
byte size, sha256, adapter version, and the publication date if the source states one.

### 3.2 Idempotency

Natural key for an observation (draft, finalised after the source audit):
`(source, commodity, market, price_type, price_date, unit_std)`. Loading uses `INSERT … ON CONFLICT`
semantics: identical values → no-op; changed values → update + revision record (P1, DE-14).
The raw file hash prevents re-processing the same payload twice.

### 3.3 Source adapters

```python
class SourceAdapter(Protocol):
    source_code: str                         # matches DataSource.code in the DB
    def discover(self, since: date | None) -> list[FetchRequest]: ...   # what to fetch (backfill or incremental)
    def fetch(self, req: FetchRequest) -> RawPayload: ...               # polite HTTP with retry/backoff
    def parse(self, raw: RawPayload) -> pd.DataFrame: ...               # source-specific columns -> interim schema
```

Adding a source = one adapter module + a `DataSource` row + alias mappings. Validation, standardisation,
dedup and loading are shared. Playwright is used only if a permitted source cannot be read with
`requests` + BeautifulSoup.

### 3.4 Freshness

Each `DataSource` stores its *verified* publication cadence and thresholds (e.g. `expected_interval`,
`delayed_after`, `stale_after`), set after the Sprint 1 audit — not assumed to be daily.

| Status | Rule (draft) |
|---|---|
| Fresh | latest observation date within `delayed_after` of today (PKT) |
| Delayed | older than `delayed_after` but within `stale_after` |
| Stale | older than `stale_after` |
| Source unavailable | the last *N* fetch attempts failed (network/HTTP/parse), regardless of data age |

The UI and the AI assistant always show *latest observation date + source*, never "today's price" unless the
observation date is today.

## 4. Database (draft — finalised in Sprints 2 and 5)

Django owns all tables. Core entities (see [DATA_DICTIONARY.md](DATA_DICTIONARY.md)):

- Catalog: `Commodity`, `CommodityAlias`, `Unit`, `UnitConversion`, `City`, `Market`, `MarketAlias`
- Sources: `DataSource` (cadence, thresholds, terms notes), `RawFetch` (file path, hash, status)
- Prices: `PriceObservation` (+ `PriceObservationRevision`, P1)
- Operations: `IngestionRun`, `IngestionIssue`, `JobRun`
- ML: `ModelVersion` (stage: candidate / production / archived, metrics JSON), `ForecastRun`, `ForecastPoint`
- Users: custom `User` model (created at project start, per Django best practice)

FastAPI reads history through a Django-migrated SQL **view** (e.g. `v_price_series`) using a read-only
Postgres role, so Django can refactor tables without breaking the ML service.

## 5. Service contracts (draft)

### 5.1 Django public API — `/api/v1` (read-only part implemented in Sprint 3; rest in Sprints 5–6)

Series parameters: `commodity`, `market` (codes from the catalog endpoints), `price_type` = `wholesale` (default) |
`retail`, optional `source`. Dates `from` / `to` are `YYYY-MM-DD`. Errors: 400 (bad/ambiguous request) or 404 (no
such series) with `{"detail": "..."}`. Prices are PKR/kg (`unit` field), rounded to 2 decimals. Anonymous GET,
120 requests/minute per IP. Implementation: `apps/analytics/{services,views,urls}.py`; every number comes from
`zariya_common.analytics.series` (the functions notebook 05 uses).

| Endpoint | Status | Purpose |
|---|---|---|
| `GET /commodities/`, `/markets/`, `/cities/`, `/sources/` | ✅ S3 | Catalog (active items) |
| `GET /prices/latest/?commodity=&market=` | ✅ S3 | Latest observation with date, source, raw hash, fetch time and freshness status |
| `GET /prices/history/?…&freq=D\|W\|M&from=&to=` | ✅ S3 | D: observed days only, with `quality_status` and `isolated_spike` flags; W/M: mean of observed days (spikes excluded) + `n_obs`, empty periods `null` |
| `GET /analytics/summary/?…` | ✅ S3 | Latest, change over 7/30/365 days, 7/30-day moving averages, last-365-day min/max/mean, coverage, freshness |
| `GET /analytics/trends/?…&freq=W\|M&ma=4` | ✅ S3 | Per period: price, `n_obs`, % change vs previous period, moving average, year-over-year % |
| `GET /analytics/seasonality/?…` | ✅ S3 | Monthly seasonal index (100 = yearly average), full years only, with `n_years` |
| `GET /analytics/compare/?commodity=&markets=a,b` or `?market=&commodities=a,b` | ✅ S3 | 2–6 series of one price type and unit on one date axis + latest/freshness of each |
| `GET /analytics/decomposition/?commodity=&market=` | ✅ 2026-12-12 | STL (statsmodels, robust, period 52, seasonal_deg 0) of the weekly mean over the last 5 years, complete weeks only: trend / seasonal / remainder per week + strengths; gaps of ≤ 2 weeks bridged for the calculation only (`bridged`, price null), a longer gap ends the window; < 104 weeks → `ok: false` with a reason |
| `GET /analytics/insights/?commodity=&market=` | ✅ 2026-12-12 | One series in its history (old + live): percentile of the latest price in 5 years, this month in every year, year x month table (index vs that year's mean), weekly volatility per year and last 52 weeks vs usual; spikes excluded |
| `GET /analytics/movers/?market=` | ✅ 2026-12-12 | Every active commodity at one market: latest price, change over 7 / 30 / 365 days, position in the 52-week range, freshness |
| `GET /analytics/report/market/?market=` | ✅ 2026-12-12 | Whole market from the full history (cached until new prices): seasonal calendar per commodity, growth per year (5 / 10 y), weekly volatility (3 y), correlation of weekly moves (core commodities first, max 15) |
| `GET /analytics/report/series/?commodity=&market=` | ✅ 2026-12-12 | One series for planning: buy-and-hold returns by month (1/2/3/6 months), yearly ranges, drawdown, weekly move histogram, same commodity in other markets (gap vs cheapest), AMIS min-max gap |
| `GET /health/data/` | ✅ S3 | Freshness per source and per series |
| `GET /forecasts/?commodity=&market=` | ✅ S5 | Stored forecast (points h = 1/2/4, model, `based_on_last_observation_date`, warnings incl. `stale_forecast`) + 26 weeks of weekly actuals; `status` = served / unavailable (gate reason) / failed / no_forecast |
| `GET /forecasts/overview/` | ✅ S5 | Status of all 21 in-scope series, production model, last forecast run |
| `GET /models/` | ✅ S5 | Model versions (production first), mirrored from the file registry |
| `GET /dashboard/?city=` | ✅ S5 | Per commodity in the city's AMIS market: latest, 7-day change, freshness, forecast (cached 5 min) |
| `GET /health/` | ✅ S5 | DB, ML service (2 s timeout; down = `unavailable`, still HTTP 200), last ingestion runs, last forecast run |
| `GET /ingestion/runs/?job=&limit=` | ✅ S5 | Recent ingestion runs with counts and error summary |
| `GET /weather/summary/?city=` | ✅ S5 | Last 30 days + 12 weeks vs normal (earlier years), with the Open-Meteo credit |
| `GET /catalog/overview/` | ✅ S5 | Counts for the read-only admin overview |
| `POST /assistant/query/` | ⏳ S6 | AI Market Analyst (rate-limited) |

### 5.2 FastAPI internal API (implemented 2026-12-03: `backend/fastapi_ml/app`)

Contract = `packages/zariya_common/schemas/forecast.py` (shared by Django's client and the service). Every failure
is an `ErrorResponse {code, detail, last_observation_date}`: `no_production_model` 503, `series_not_served` 409
(serving-gate reason), `unknown_series` 404, `bad_horizon` / `bad_request` 422, `data_unavailable` 503,
`unauthorized` 401 (header `X-Internal-Token`), `model_error` 500. The forecast origin is the last complete W-WED
week; points are weekly-mean prices for origin + h weeks.

| Endpoint | Purpose |
|---|---|
| `GET /health` | Liveness + whether a production model is loaded |
| `GET /v1/models` | Loaded model versions and metadata |
| `POST /v1/forecast` | Forecast for one series |

Draft forecast response (shared Pydantic schema in `packages/zariya_common/schemas`):

```json
{
  "series": {"commodity": "tomato", "market": "lahore-...", "price_type": "wholesale", "unit": "PKR/kg"},
  "model": {"version": "...", "family": "...", "trained_on_until": "YYYY-MM-DD"},
  "based_on_last_observation_date": "YYYY-MM-DD",
  "generated_at": "ISO-8601 UTC",
  "points": [{"date": "YYYY-MM-DD", "step": 1, "yhat": 0.0, "lower": null, "upper": null}],
  "warnings": ["stale_input"]
}
```

(The `0.0`/`null` values above are schema placeholders, not data.)

### 5.3 Forecast flow

Daily: scheduler → ingestion → `regenerate_forecasts` command (Django) → `POST /v1/forecast` per active
series → store `ForecastRun`/`ForecastPoint`. The frontend reads stored forecasts (fast, works when FastAPI is
down). If FastAPI is unavailable, Django returns the last stored forecast with its generation date and a
warning — it never crashes.

## 6. Machine learning lifecycle

- **Experiments** in `notebooks/machine_learning/` using reusable code in `pipelines/forecasting/`.
- **Registry (MVP)**: `artifacts/models/<model_name>/<version>/` with `model.*`, `metadata.json`
  (architecture, params, data version, training period, metrics, created_at), mirrored as a `ModelVersion`
  row. MLflow is optional (ADR-0006).
- **Inference** (daily) and **retraining** (weekly, P1) are separate processes.
- **Promotion gate**: candidate must beat the seasonal-naive baseline and not be worse than current production
  by more than a configured tolerance on the same walk-forward evaluation window; otherwise it stays
  `candidate`. Promotion is recorded, never implicit.

## 7. AI Market Analyst

LangGraph `StateGraph` in `ai/graphs`, executed in-process by Django's assistant endpoint. Tools depend on a
`ZariyaDataGateway` protocol:

- Production gateway → Django service-layer functions (same queries the REST API uses) and the forecast store.
- Test gateway → fixtures (clearly labelled), for unit tests and offline evaluation.

LLM: free open-weight models via Groq or OpenRouter (ADR-0007), model from `LLM_MODEL`, chosen in Sprint 6.
LangSmith tracing is enabled only when `LANGSMITH_TRACING=true` **and** a key is present; otherwise the app
logs "remote tracing disabled" and continues. Details: [LANGGRAPH_DESIGN.md](LANGGRAPH_DESIGN.md),
[LANGSMITH_EVALUATION.md](LANGSMITH_EVALUATION.md).

## 8. Notebooks, Pandas and PySpark

- **Jupyter** is the interactive environment; **Pandas** is the MVP processing library; **PySpark** is a
  different processing engine that can also run *inside* Jupyter. They are complementary, not alternatives.
- Production ETL = Pandas modules in `pipelines/`, called by Django management commands.
- `06_pyspark_etl_experiment.ipynb` re-implements the same transformations in local-mode PySpark and compares
  outputs. Spark moves to production only with a measured need ([PYSPARK_ETL_DECISION.md](PYSPARK_ETL_DECISION.md)).

## 9. Scheduling (ADR-0004, proposed)

APScheduler running in a dedicated `scheduler` container (Django image) triggers management commands on cron
expressions from env vars. Every job writes a `JobRun` row (start, end, status, retries, error). Retries with
exponential backoff for network errors. Celery + Redis only if we later need distributed queues.

## 10. Deployment topology (Sprint 7)

Docker Compose on one budget Linux VPS: `proxy` (Caddy, TLS), `frontend` (static build served by Caddy),
`django` (gunicorn), `fastapi-ml` (uvicorn), `db` (PostgreSQL, volume), `scheduler` (ingestion + forecast
jobs), `trainer` (P1, weekly retraining). Volumes: `pgdata`, `raw_data`, `artifacts`. Details:
[DEPLOYMENT.md](DEPLOYMENT.md).

## 11. Cross-cutting concerns

| Concern | Approach |
|---|---|
| Configuration | Environment variables (`.env` locally, server env in production); `.env.example` documents all keys |
| Time | Timestamps in UTC; price dates as calendar dates in Asia/Karachi |
| Money | PKR as `NUMERIC(12,2)`; never float in the DB |
| Logging | Structured logs (JSON in production) with job/run ids; container stdout |
| Errors | Typed errors per layer; external failures (source, ML, LLM) degrade gracefully |
| Security | Secrets in env; DB read-only role for FastAPI; internal token between Django and FastAPI; Django production security settings; rate-limited assistant endpoint |
| Versions | Python 3.12, Django 5.2 LTS, pinned dependencies with lockfiles (ADR-0002) |
