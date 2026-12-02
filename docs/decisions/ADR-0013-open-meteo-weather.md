# ADR-0013 — Use Open-Meteo weather under a documented robots.txt exemption

- **Status:** Accepted — owner decision 2026-12-02 · **Date:** 2026-12-02
- **Related:** ADR-0008 (sources; Open-Meteo was P1 pending this decision), ADR-0012 (forecasting problem),
  `docs/DATA_SOURCES.md` S5, CLAUDE.md rule 2.

## Context
Weather (rain, temperature) affects crop supply and might improve price forecasts. Open-Meteo's Historical Weather
API returns daily weather for Lahore, Faisalabad and Multan back to 2008 without a key. Two signals conflict:

- **Terms (checked 2026-11-27):** the free API is offered for programmatic use, **non-commercial only**
  (< 10,000 calls/day, 5,000/hour, 600/minute), data **CC BY 4.0** — attribution required; commercial use needs a
  paid plan.
- **robots.txt** on `archive-api.open-meteo.com` and `api.open-meteo.com`: `User-agent: * / Disallow: /`.

CLAUDE.md rule 2 says never bypass robots/terms restrictions, so Sprint 1 skipped the source and asked the owner.
Zariya is a **non-commercial semester project**.

## Decision
1. **Use Open-Meteo under a per-source exemption**: the API's own terms explicitly offer it for programmatic,
   non-commercial use, and we stay inside those terms. The exemption covers this source only; every other source
   keeps the robots.txt check. In code it lives in one place: `open_meteo.weather_http_client()`
   (`PoliteHttpClient(respect_robots=False)`); all other politeness rules still apply (descriptive User-Agent,
   ≥ 5 s between requests, retries with backoff).
2. **Attribution everywhere the data is shown or reported**: "Weather data by Open-Meteo.com (CC BY 4.0)" — README,
   app footer / weather views (Sprint 5), and the project report.
3. **Non-commercial only.** If Zariya becomes commercial (paid users, ads), switch to Open-Meteo's paid plan or remove
   weather. This is recorded in the source's `terms_notes` and in DATA_SOURCES.md.
4. **Light usage:** backfill = one request per city per year (2008 → yesterday ≈ 19 × 3 = 57 requests, once); daily
   update = one request per city re-checking the last 14 days. Far below the free limits.
5. **Storage and provenance like prices:** raw JSON → immutable raw zone (sha256, fetch time) → `RawFetch` →
   table `weather_weatherdaily` (one row per city per day, °C / mm, `NUMERIC`). Only days up to **yesterday (PKT)**
   are stored (today's value is incomplete); nulls stay null; implausible values are rejected and logged; revised
   recent values update the row, bump `revision` and point at the newer payload. Weather is never mixed into price
   tables.
6. **Coordinates are database-driven:** `City.latitude/longitude` (approximate city centres, seeded).
7. **Modelling use (Sprint 4):** weather is an **ablation**, not a dependency. Features use only past weather
   (e.g. rainfall / temperature anomalies over the previous 4/8/12 weeks), never actual future weather (rule 7).
   Weather features are kept only if they improve walk-forward error versus the same model without them.

## Consequences
- New Django app `apps.weather`, command `ingest_weather`, GitHub Actions `ingest-weather-backfill.yml` (manual, once)
  and a `weather` job in `ingest-daily.yml`; local scheduler job `weather_daily`.
- Freshness: the `open_meteo` source's freshness is computed from its latest weather day.
- A future licence/terms change at Open-Meteo, or a commercial launch, requires revisiting this ADR.

## Alternatives considered
- **Skip weather** (Claude's earlier recommendation for the MVP): simplest, but loses a feature the owner wants
  evaluated for the semester report.
- **Download weather manually** via the website: avoids automation but loses provenance and daily updates; the
  robots.txt question would be the same in spirit.
