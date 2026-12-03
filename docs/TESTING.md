# Testing Strategy

Status: **Active (Sprint 2, 2026-11-27).** 62 tests pass on PostgreSQL 17 (`uv run pytest`, ~8 s): pipelines (raw store,
HTTP client, AMIS/PBS parsers, processing), Django (models/constraints, seed, idempotent loading + revisions,
ingestion jobs, freshness, scheduler, admin pages). Frontend/ML/AI suites are added in later sprints.

## 1. Principles

- A sprint is complete only when its acceptance tests pass — file creation is not completion.
- Test critical behaviour first: idempotency, provenance, unit conversion, freshness, leakage, contracts,
  graceful degradation, grounded AI answers.
- Tests use small, labelled fixtures (saved raw files from real sources where licensing allows, or synthetic
  fixtures clearly marked as synthetic). Fixtures never leak into production data.
- External services (sources, LLM, LangSmith) are mocked in unit tests; live checks are separate and opt-in.

## 2. Test layers

| Layer | Tooling | Location | Examples |
|---|---|---|---|
| Unit — pipelines | pytest | `pipelines/tests/` | adapter parsing on saved raw files, validation rules, alias mapping, unit conversion, dedup |
| Unit — shared | pytest | `packages/zariya_common/tests/` | hashing, date utilities, schemas |
| Database / Django | pytest + pytest-django | `backend/django_core/tests/` | model constraints (natural key), idempotent upsert, freshness computation, migrations apply |
| API integration — Django | pytest + DRF test client | `backend/django_core/tests/api/` | endpoints, filters, permissions, error/empty states |
| ML service | pytest + FastAPI TestClient | `backend/fastapi_ml/tests/` | `/health`, `/v1/forecast` schema, model-missing behaviour |
| ML pipeline | pytest | `pipelines/tests/forecasting/` | split chronology, no-leakage assertions, metric functions, promotion gate |
| AI | pytest (+ LangSmith eval) | `ai/tests/`, `ai/evaluations/` | nodes, graph with fixture gateway, number verification |
| Frontend components | Vitest + Testing Library | `frontend/src/**/*.test.tsx` | loading/error/empty states, freshness badge, demo badge, charts render |
| End-to-end smoke | Playwright | `tests/e2e/` | stack up → dashboard loads real data → forecast page → assistant answers |

## 3. Required system validations (from the brief)

| Validation | Test |
|---|---|
| Django ↔ PostgreSQL | migrations + DB tests run against the Compose Postgres |
| Django ↔ FastAPI | client tests against a running FastAPI (integration) + mocked failure tests |
| React ↔ Django | E2E smoke + API client tests |
| Forecast endpoints return valid structured responses | schema validation tests on both services |
| Missing data handled | API + AI tests with empty series |
| Stale observations identified | freshness unit tests with fixed "today" |
| Model failures don't crash the app | FastAPI down / model missing → Django serves last stored forecast with warning |

## 4. Commands (become verified as each suite lands)

```powershell
# Everything Python (verified 2026-11-27); Django tests use PostgreSQL when POSTGRES_HOST is set in .env
docker compose up -d db
uv run pytest
# Subsets
uv run pytest pipelines
uv run pytest backend/django_core/tests
uv run pytest backend/fastapi_ml/tests          # FastAPI ML service (needs: uv sync --group api --group ml)
# Frontend (verified 2026-12-03): Vitest + Testing Library + MSW (mocked API, test-only fixtures)
cd frontend; npm install; npm test; npm run lint; npm run build
# End-to-end (Sprint 7)
docker compose up -d; cd frontend; npx playwright test
```

## 5. CI (P1)

`.github/workflows/ci.yml` on every push/PR: Python tests on a throw-away PostgreSQL container (groups dev + api + ml;
torch is not installed there, so the GRU tests are skipped in CI and run locally), and a `frontend` job (lint, Vitest,
type-check + build).

## 6. Definition of done (per feature)

Code + tests + docs updated; tests pass locally; evidence recorded in PROGRESS.md; no secrets/data committed.
