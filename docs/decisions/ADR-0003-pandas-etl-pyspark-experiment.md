# ADR-0003 — Pandas for production ETL; PySpark as a local experiment

- **Status:** Accepted · **Date:** 2026-11-26

## Context
Expected MVP data volume (a handful of commodities × three cities × daily/weekly observations over a few years)
is small — likely well under millions of rows — although the actual size is unknown until Sprint 1. Spark adds
JVM, configuration and operational overhead (and Windows-specific setup). The brief requires a PySpark notebook
experiment for learning and evaluation but not production Spark.

## Decision
- Production ETL: modular **Pandas** functions in `pipelines/`, executed by Django management commands.
- Transformations are written as pure functions (DataFrame in → DataFrame out) so they can be re-implemented in
  PySpark if ever needed.
- `notebooks/data_engineering/06_pyspark_etl_experiment.ipynb` runs **local-mode** PySpark on the same input,
  compares outputs with Pandas and records timing/memory observations.
- Spark is adopted for production only if the criteria in `docs/PYSPARK_ETL_DECISION.md` are met with measured
  evidence.

## Consequences
- Simple deployment (no JVM in production containers).
- PySpark setup issues on Windows cannot block the MVP.

## Alternatives considered
- Spark-first ETL: rejected for MVP — overhead without measured need.
- Polars/DuckDB: capable and fast, but not requested; can be reconsidered if Pandas becomes a bottleneck.
