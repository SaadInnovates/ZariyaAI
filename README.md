# Zariya

**Agricultural commodity price intelligence and forecasting for Pakistan** — starting with Punjab
mandi (wholesale market) prices for Lahore, Faisalabad and Multan.

Zariya collects prices from verified public sources, keeps the raw data and its provenance, cleans and
validates it, stores it in PostgreSQL, analyses it, forecasts future prices with statistical, ML and deep
learning models, and explains it all through a web dashboard and an AI Market Analyst.

> **Status: Sprint 1 (data source feasibility), 2026-11-27.** Sources audited; AMIS proposed as the primary
> wholesale source. No production ingestion yet and no model trained. See [`docs/PROGRESS.md`](docs/PROGRESS.md).

## Quick start (Python environment)

```powershell
cd C:\Users\<you>\Dev\ZariyaAI\Zariya
uv sync                                   # creates .venv with Python 3.12 + pinned packages (uv.lock)
uv run pytest                             # run the test suite
uv run python scripts/run_notebook.py notebooks/data_engineering/01_source_audit.ipynb
uv run jupyter lab                        # interactive notebooks (kernel: "Python 3 (ipykernel)")
```
The same commands work in CMD (use `cd /d …`).

## Planned architecture at a glance

```
React (Vite, TS, Tailwind) ──HTTP──▶ Django + DRF (primary backend) ──internal HTTP──▶ FastAPI (ML inference)
                                          │   ▲                                            │
                                          ▼   │ LangGraph AI Market Analyst (in-process)    │ read-only
                                      PostgreSQL ◀─────────────────────────────────────────┘
                                          ▲
              Scheduler/worker ── Pandas ETL pipelines ◀── source adapters (AMIS, PBS, …) ──▶ data/raw (immutable)
```

Details: [`docs/ARCHITECTURE.md`](docs/ARCHITECTURE.md).

## Repository layout

| Path | Purpose |
|---|---|
| `backend/django_core/` | Django + DRF — primary backend (created in Sprint 5 via `django-admin startproject`) |
| `backend/fastapi_ml/` | FastAPI ML inference service |
| `frontend/` | React + Vite + TypeScript + Tailwind dashboard (created in Sprint 5 via `npm create vite`) |
| `pipelines/` | Pandas ETL: ingestion adapters, processing, forecasting and retraining jobs |
| `packages/zariya_common/` | Shared configuration, schemas and utilities |
| `ai/` | LangGraph AI Market Analyst, tools, prompts, LangSmith evaluations |
| `notebooks/` | Jupyter notebooks for data engineering, analytics, ML and the PySpark experiment |
| `data/` | Local data lake (raw / interim / processed / external / sample) — **contents not in Git** |
| `artifacts/` | Models, metrics, figures, executed notebook runs — **contents not in Git** |
| `deployment/` | Dockerfiles and VPS scripts (Sprint 7) |
| `scripts/` | Developer utilities (e.g. `check_env.py`) |
| `tests/` | Cross-service integration and end-to-end tests |
| `docs/` | All project documentation and architecture decision records |

## Prerequisites

| Tool | Needed from | Notes |
|---|---|---|
| Git | Sprint 0 | |
| [uv](https://docs.astral.sh/uv/) + Python 3.12 | Sprint 1 | `uv` creates the project virtual environment with Python 3.12 |
| Docker Desktop (running) | Sprint 2 | Runs PostgreSQL locally and the full stack later |
| Node.js ≥ 20 + npm | Sprint 5 | Frontend |
| JDK 17/21/25 + `JAVA_HOME` | Sprint 2 (PySpark notebook only) | See [`docs/PYSPARK_ETL_DECISION.md`](docs/PYSPARK_ETL_DECISION.md) |
| Groq or OpenRouter API key (free tier) | Sprint 6 | AI Market Analyst (open-weight models; optional until then) |
| LangSmith API key | later | Remote tracing; the app runs without it (none yet) |

Check everything at once:

```powershell
# PowerShell or CMD, from the repository root
python scripts\check_env.py
```

The checker exits with code 0 if nothing required for the current sprint is missing; later-sprint tools are
reported as `WARN`.

## Initial setup (Sprint 0)

```powershell
# PowerShell
cd C:\Users\<you>\Dev\ZariyaAI\Zariya
git status                      # repository is initialised on branch main
python scripts\check_env.py     # verify prerequisites
Copy-Item .env.example .env     # only needed from Sprint 2; never commit .env
```

```bat
:: CMD
cd /d C:\Users\<you>\Dev\ZariyaAI\Zariya
git status
python scripts\check_env.py
copy .env.example .env
```

The Python virtual environment, dependency lockfile, Docker Compose file and service scaffolds are created
in the sprint that first needs them (see [`docs/SPRINT_PLAN.md`](docs/SPRINT_PLAN.md)), so every file in the
repository has been verified when it is added.

## Documentation index

| Document | Contents |
|---|---|
| [PROJECT_OVERVIEW](docs/PROJECT_OVERVIEW.md) | Vision, scope, users, glossary |
| [REQUIREMENTS](docs/REQUIREMENTS.md) | Functional / non-functional requirements with priorities |
| [ARCHITECTURE](docs/ARCHITECTURE.md) | Service boundaries, data flow, contracts |
| [SPRINT_PLAN](docs/SPRINT_PLAN.md) | Time-boxed sprint plan, dependencies, risks, acceptance criteria |
| [PROGRESS](docs/PROGRESS.md) | Checklists, delivery tracker, evidence log |
| [DECISIONS](docs/DECISIONS.md) | Architecture decision record (ADR) index |
| [DATA_SOURCES](docs/DATA_SOURCES.md) | Source research and verification checklist |
| [DATA_DICTIONARY](docs/DATA_DICTIONARY.md) | Draft data model and field definitions |
| [NOTEBOOK_WORKFLOW](docs/NOTEBOOK_WORKFLOW.md) | How notebooks are created, run, submitted and reviewed |
| [PYSPARK_ETL_DECISION](docs/PYSPARK_ETL_DECISION.md) | Jupyter vs Spark, local experiment plan, adoption criteria |
| [ML_EXPERIMENTS](docs/ML_EXPERIMENTS.md) | Forecasting plan, leakage rules, metrics, experiment log |
| [LANGGRAPH_DESIGN](docs/LANGGRAPH_DESIGN.md) | AI Market Analyst graph, state, tools |
| [LANGSMITH_EVALUATION](docs/LANGSMITH_EVALUATION.md) | Tracing configuration and evaluation set |
| [OPERATIONS](docs/OPERATIONS.md) | Running ingestion, backfill, scheduler, freshness; troubleshooting |
| [TESTING](docs/TESTING.md) | Test strategy and commands |
| [DEPLOYMENT](docs/DEPLOYMENT.md) | Docker Compose / VPS deployment plan |

## Ground rules

Zariya never fabricates prices, dates or metrics; never labels an old observation as today's price; never
mixes wholesale and retail series; and never bypasses a source's access restrictions. See `CLAUDE.md`.
The one documented exception is Open-Meteo, used within its published API terms (ADR-0013).

## Data credits

- Wholesale prices: Agriculture Marketing Information Service (AMIS), Directorate of Agriculture (E&M) Punjab — amis.pk
- Retail prices: Pakistan Bureau of Statistics, Sensitive Price Indicator — pbs.gov.pk
- **Weather data by [Open-Meteo.com](https://open-meteo.com/) (CC BY 4.0)** — used for non-commercial purposes only
  (this is a non-commercial semester project).
