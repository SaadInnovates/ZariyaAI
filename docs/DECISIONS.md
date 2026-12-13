# Architecture Decisions — Index

Each significant decision has a short ADR (Architecture Decision Record) in [`decisions/`](decisions/):
context → decision → consequences → alternatives. Status: **Accepted**, **Proposed** (to be confirmed with
evidence in the sprint noted), **Superseded**.

| ADR | Title | Status | Date |
|---|---|---|---|
| [0001](decisions/ADR-0001-monorepo-layout.md) | Monorepo layout and deviations from the proposed tree | Accepted | 2026-11-26 |
| [0002](decisions/ADR-0002-runtime-and-version-baseline.md) | Python 3.12 + uv, Django 5.2 LTS, pinned versions | Accepted | 2026-11-26 |
| [0003](decisions/ADR-0003-pandas-etl-pyspark-experiment.md) | Pandas for production ETL; PySpark as a local experiment | Accepted | 2026-11-26 |
| [0004](decisions/ADR-0004-scheduler.md) | APScheduler in a scheduler container; no Celery/Redis for MVP | Accepted (implemented 2026-11-27) | 2026-11-26 |
| [0005](decisions/ADR-0005-service-and-data-ownership.md) | Django owns the schema; FastAPI reads via a view; internal HTTP | Accepted | 2026-11-26 |
| [0006](decisions/ADR-0006-model-registry.md) | File-based model registry + DB metadata; MLflow optional | Proposed (confirm Sprint 4) | 2026-11-26 |
| [0007](decisions/ADR-0007-llm-provider-and-agent-hosting.md) | Free open-weight LLMs via Groq / OpenRouter; LangGraph in-process in Django; LangSmith configured, disabled until a key exists | Accepted (revised 2026-11-27) | 2026-11-26 |
| [0008](decisions/ADR-0008-mvp-data-sources.md) | AMIS primary (wholesale); PBS SPI supplementary (retail, incl. chicken); KP FMIS & Open-Meteo P1 | Accepted (full notebook 01 run reviewed) | 2026-11-27 |
| [0009](decisions/ADR-0009-administration-ui.md) | Django Admin for management + read-only React admin overview | Accepted | 2026-11-27 |
| [0010](decisions/ADR-0010-natural-key-and-revisions.md) | Observation natural key, idempotent loading, revision history | Accepted | 2026-11-27 |
| [0011](decisions/ADR-0011-split-deployment-and-hosted-collection.md) | Split deployment (static frontend + app host + managed DB); GitHub Actions data collection; weekly sampling of 2008–2018 | Accepted direction (providers in Sprint 7) | 2026-11-28 |
| [0012](decisions/ADR-0012-forecast-frequency-and-horizons.md) | Weekly (W-WED) forecasts of AMIS FQP, horizons 1/2/4 weeks, all 3 cities in scope (21 series; forecasts served only where data is current — 16 today), naive-scaled promotion gate, isolated spikes excluded | Accepted (owner approved 2026-12-02, §8 revised) | 2026-11-30 / 2026-12-02 |
| [0013](decisions/ADR-0013-open-meteo-weather.md) | Open-Meteo weather under a documented per-source robots.txt exemption (non-commercial semester project, CC BY 4.0 attribution); weather as a Sprint 4 ablation | Accepted (owner 2026-12-02) | 2026-12-02 |
| [0014](decisions/ADR-0014-model-training-on-colab.md) | Train/select models on Google Colab: verified dataset snapshot in, results + registry out via the private bucket; same-pairs selection; promotion only via the gate | Accepted (owner 2026-12-03) | 2026-12-03 |
| [0015](decisions/ADR-0015-forecast-all-commodities.md) | Forecast every commodity that can be forecast honestly: scope from `Commodity.forecast_enabled`, season-aware serving gate (`out_of_season`), per-series MASE < 1 check; Sprint 7 after the MVP stop | Accepted (owner 2026-12-12) | 2026-12-12 |
| [0016](decisions/ADR-0016-vercel-and-github-actions-deployment.md) | Deployment: Vercel (frontend + Django API, one domain), Supabase (transaction pooler), weekly forecasts by a GitHub Actions CPU job; supersedes the ADR-0011 2026-12-02 revision; revised 2026-12-13: API pinned to `syd1` next to the database, assistant loaded lazily (cold start) | Accepted (owner 2026-12-13) | 2026-12-13 |

Planned ADRs: production model selection & promotion thresholds (Sprint 4), auth model
(Sprint 5), reverse proxy & VPS choice (Sprint 7).
