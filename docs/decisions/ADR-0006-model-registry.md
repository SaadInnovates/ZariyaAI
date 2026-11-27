# ADR-0006 — Model registry: files + DB metadata; MLflow optional

- **Status:** Proposed (confirm in Sprint 4) · **Date:** 2026-11-26

## Context
We must record architecture, parameters, data version, training period, metrics, date, version and artifacts
for every model, and promote models only through an evaluation gate. MLflow is welcome if it does not threaten
the deadline; it adds a tracking server/store and another moving part in deployment.

## Decision
- **MVP registry** = `artifacts/models/<model_name>/<version>/` containing the serialised model and
  `metadata.json` (architecture, params, feature list, data snapshot id/hash, training window, evaluation
  windows, metrics by horizon, created_at, code version), mirrored in a Django `ModelVersion` row with
  `stage ∈ {candidate, production, archived}`.
- **Promotion gate** (thresholds finalised in Sprint 4): candidate must beat seasonal naive on the walk-forward
  evaluation and must not be worse than the current production model beyond a configured tolerance on the same
  window. Promotion is an explicit, logged action.
- **MLflow** may be used locally in notebooks (`MLFLOW_ENABLED=true`) for experiment comparison; it is not a
  runtime dependency of the deployed services.

## Consequences
- No extra service in production; registry is inspectable in Django admin and the Data Health page.

## Alternatives considered
- MLflow tracking server + model registry in production: richer UI, more ops overhead; revisit post-MVP.
