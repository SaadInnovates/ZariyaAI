# ADR-0008 — MVP data sources

- **Status:** Accepted (evidence: full notebook run `20261127T093418Z`, reviewed 2026-11-27; owner sign-off on the
  open points in PROGRESS.md pending) · **Date:** 2026-11-27

## Context
Sprint 1 inspected five candidate sources (evidence in `docs/DATA_SOURCES.md`). Requirements: Punjab (Lahore,
Faisalabad, Multan), commodities tomato, onion, potato, wheat, rice, sugar, chicken; historical backfill; never mix
wholesale and retail.

## Decision
1. **AMIS = primary source (wholesale mandi prices).** Daily Min / Max / FQP per city, history back to 2008 on
   spot checks. Collected via the site's own date form, over HTTP (HTTPS is not available on the server), ≥ 5 s
   between requests, off-peak, descriptive User-Agent, raw copies kept, attribution shown.
   Ingestion unit = **city view** (one request per city × date returns every commodity).
2. **PBS weekly SPI = supplementary retail source**, a separate `retail` price type; never merged with AMIS
   wholesale series. It is the only Punjab source found with **chicken** (Farm Broiler, live, retail).
3. **Chicken in the MVP:** shown as latest/accumulating weekly retail data with clear labelling; **no chicken
   forecast in the MVP** (no backfill available yet). Revisit if a PBS archive is found.
4. **Wheat, sugar and rice:** forecast only for city × commodity pairs whose AMIS coverage is sufficient.
   From the full audit: Lahore has essentially no wheat (0.09) or rice IRRI (0.00) and no sugar since 2023;
   Faisalabad/Multan cover them on ~58–81% of probe dates (see DATA_SOURCES.md §4). 2012 shows an empty AMIS grid.
5. **KP FMIS** (daily, since 2025-06, KP districts) → P1/P2 regional expansion. **Open-Meteo** → P1, pending the
   owner's robots.txt decision. **Qeemat Punjab** → not usable (app-only).

## Consequences
- Series key includes `price_type`; wholesale (AMIS) and retail (PBS) appear as distinct series in the UI and AI.
- Backfill ≈ 20,700 AMIS requests (~29 h at 5 s spacing, ~0.6 GB compressed raw) → resumable, throttled
  background job (Sprint 2), most recent years first.
- Re-fetch the last few days on every incremental run (AMIS rates arrive during the day and may change).
- Legal follow-up: AMIS shows "All rights reserved" with no reuse terms → owner to contact AMIS before a public or
  commercial launch.

## Alternatives considered
- PBS as primary: weekly, retail-only and no linked history → not suitable as the forecasting backbone.
- KP FMIS as primary: strong structure but outside the Punjab scope and only ~18 months of history.
