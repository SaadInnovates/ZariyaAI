# ADR-0010 — Observation natural key, idempotent loading and revisions

- **Status:** Accepted · **Date:** 2026-11-27

## Context
Ingestion must be re-runnable without duplicates (DE-07), keep provenance (DE-11) and keep history when a source
changes a published value (DE-14). The audit showed AMIS rates arrive during the day and can change, so recent days
are re-fetched on every run.

## Decision
- **Natural key** of `PriceObservation`: `(source, commodity, market, price_type, price_date, unit_std)`, enforced by a
  database unique constraint (`uniq_observation_natural_key`). Wholesale and retail differ in `price_type` and in
  `market` (AMIS city market vs PBS retail survey), so they can never collide or merge.
- **Load rule** (`apps/prices/services.upsert_observations`):
  - no row for the key → insert;
  - same values → unchanged (re-running a job is a no-op);
  - different values **from a later fetch** → old values saved in `PriceObservationRevision`, row updated,
    `revision += 1`, `raw_fetch` points to the new payload;
  - a payload fetched **earlier** than the stored one never overwrites it.
- **Within a batch**, exact duplicates collapse and conflicting rows keep the latest fetch; superseded rows are logged
  as `superseded_in_batch` issues.
- **Invalid rows** (validation rules in `pipelines/processing/validate.py`) are never loaded; they are logged as
  `IngestionIssue`s. Suspect rows are loaded with `quality_status='suspect'` and their flags.
- Values are compared at 4 decimal places (`NUMERIC(14,4)`).
- **Raw payloads** are deduplicated by SHA-256 per source; `RawFetch` is unique on `(source, sha256)`.

## Consequences
- Backfill and incremental runs can be repeated or resumed safely (tested end-to-end on PostgreSQL).
- Revision history explains every changed number; forecasts can be traced to the exact payload used.
