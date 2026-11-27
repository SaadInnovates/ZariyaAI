# ADR-0005 — Service and data ownership

- **Status:** Accepted · **Date:** 2026-11-26

## Context
Two Python backends (Django and FastAPI) share one PostgreSQL database. Without clear ownership, schemas and
business logic get duplicated and migrations conflict.

## Decision
- **Django owns every table and all migrations.** Business logic (catalog, prices, analytics, freshness,
  forecast storage, model metadata) lives in Django apps or in framework-free `pipelines/` functions called by
  Django.
- **FastAPI is stateless inference.** It reads price history via a Django-migrated SQL view
  (e.g. `v_price_series`) using a **read-only** Postgres role, loads model artifacts from the artifacts volume,
  and returns forecasts. It does not write business tables.
- **Django → FastAPI** over internal HTTP with a shared token header, a timeout, and graceful degradation
  (serve the last stored forecast with its date and a warning).
- **Shared schemas** (forecast request/response) live in `packages/zariya_common/schemas` so both services
  validate the same contract.
- The React frontend calls only Django.

## Consequences
- One migration history; FastAPI is insulated from table refactors by the view.
- Forecasts are precomputed and stored, so dashboards are fast and survive ML-service outages.

## Alternatives considered
- FastAPI with its own SQLAlchemy models/migrations: duplicate schema ownership — rejected.
- Django passing full history in each forecast request: simple but heavy payloads; acceptable fallback if the
  view approach causes problems.
