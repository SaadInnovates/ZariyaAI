# Project Overview — Zariya

## Vision

Zariya ("means/channel" in Urdu) gives traders, farmers, analysts and policy watchers in Pakistan a
trustworthy view of agricultural commodity prices: what prices **were** (verified history), what they
**are** (latest available observation, clearly dated), and what they **may become** (forecasts with
honest uncertainty).

## Problem

Official price information is published by several agencies, in different formats, at different
frequencies, with inconsistent commodity names, units and market names. Historical data is hard to
assemble, and there is no single place to compare markets, see trends, and get forecasts.

## MVP scope (18–21 days, from 2026-11-26)

| In scope | Out of scope for MVP |
|---|---|
| Punjab markets: Lahore, Faisalabad, Multan (subject to verified source coverage) | Nationwide coverage |
| Configurable commodities, starting with tomato, onion, potato, wheat, rice, sugar, chicken | Hardcoded commodity lists |
| At least one verified price source with historical backfill and scheduled incremental ingestion | Bypassing access restrictions |
| Pandas ETL with provenance, validation, standardisation, deduplication | Distributed Spark/Kafka/Kubernetes |
| EDA + analytics APIs + React dashboard | Native mobile app |
| Baselines, one statistical model, XGBoost, one executed LSTM/GRU | Every model family "for completeness" |
| FastAPI inference service, Django primary backend | Duplicated business logic across services |
| LangGraph AI Market Analyst with real tools + LangSmith tracing/eval | Multi-agent systems |
| Local PySpark ETL experiment notebook | Production Spark (unless measured need) |
| Docker Compose deployment to a budget Linux VPS | Expensive managed services |

Priorities (P0/P1/P2) are defined in [REQUIREMENTS.md](REQUIREMENTS.md).

## Intended users

| User | Needs |
|---|---|
| Trader / wholesaler | Latest prices per mandi, market comparison, short-horizon outlook |
| Farmer / grower association | Seasonal trends, which market pays better, when prices typically rise |
| Analyst / journalist / policy watcher | Historical series, statistics, downloadable evidence, source attribution |
| Zariya admin | Manage commodities, markets and sources; monitor ingestion and models |

## Product principles

1. **Evidence first** — every number links to a source and an observation date.
2. **Honest freshness** — stale data is labelled stale; forecasts are labelled forecasts.
3. **Simple, robust engineering** — the simplest architecture that meets the requirements.
4. **Bilingual** — English UI; AI assistant answers in English or Urdu.

## Glossary

| Term | Meaning |
|---|---|
| **Mandi** | Wholesale agricultural market (e.g. a fruit & vegetable market in a city) |
| **Wholesale price** | Price at the mandi between traders; typically quoted as min / max (and sometimes modal/average) |
| **Retail price** | Price paid by consumers in shops; a different series from wholesale |
| **Observation / price date** | The date the price applies to, as published by the source |
| **Fetch timestamp** | When Zariya downloaded the data (UTC) |
| **Freshness** | How recent the latest observation is relative to the source's normal publication schedule |
| **Series** | One time series = commodity × market × price type × standard unit (× source) |
| **Backfill** | Loading historical data once |
| **Incremental ingestion** | Loading only new data on a schedule |
| **Idempotent** | Re-running a job produces the same database state (no duplicates) |
| **ETL** | Extract → Transform → Load: the pipeline that turns source files into clean database rows |
| **Raw zone** | Immutable copies of exactly what the source returned |
| **Provenance** | The record of where each value came from (source, URL, fetch time, file hash) |
| **Maund** | Traditional unit of weight in Pakistan (commonly 40 kg); conversion must be verified per source |
| **Horizon** | How far ahead a forecast predicts (e.g. 1, 3, 7, 14 steps) |
| **Walk-forward validation** | Repeatedly training on the past and testing on the next period, moving forward in time |
| **Baseline** | A simple forecast (naive, seasonal naive, moving average) every model must beat |
| **ADR** | Architecture Decision Record — a short document explaining a significant technical decision |
