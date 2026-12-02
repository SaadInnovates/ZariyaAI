# Data Dictionary — Draft v0.1

Status: **v0.2 (2026-11-27)** — implemented as Django models in `backend/django_core/apps/*/models.py` (migrations
0001). Where this document and the models differ, the models are authoritative. Changes vs. the Sprint 0 draft:
`UnitConversion` replaced by `Unit.kg_per_unit` + `UnitAlias`; prices gain `fqp_price`/`fqp_price_std` (AMIS FQP kept
as published, not relabelled as an average); freshness gains a `no_data` status.

Conventions: timestamps `timestamptz` in UTC; `price_date` is a calendar date in Asia/Karachi; money is PKR
`NUMERIC(12,2)`; codes are lowercase slugs; every table has `created_at`/`updated_at`.

## 1. Catalog

### Commodity
| Field | Type | Notes |
|---|---|---|
| id | bigint PK | |
| code | slug, unique | e.g. `tomato` |
| name_en / name_ur | text | Display names |
| category | text | vegetable, grain, poultry, … |
| default_unit | FK Unit | Standard unit for this commodity's series |
| is_active | bool | Controls ingestion/forecasting without code changes |

### CommodityAlias
| Field | Type | Notes |
|---|---|---|
| commodity | FK | |
| source | FK DataSource, nullable | Alias may be source-specific |
| alias | text | Exactly as published (incl. Urdu/variants) |
| unique | (source, alias) | Unmapped aliases are reported, never guessed |

### Unit / UnitConversion
| Field | Type | Notes |
|---|---|---|
| Unit.code | slug | `pkr_per_kg`, `pkr_per_40kg`, `pkr_per_100kg`, `pkr_per_dozen`, … (final list from audit) |
| UnitConversion.from_unit / to_unit / factor | FK, FK, numeric | Only physically valid conversions (weight→weight); none between incompatible units |
| UnitConversion.source_note | text | Where the conversion factor was verified |

### City / Market / MarketAlias
| Field | Type | Notes |
|---|---|---|
| City.code, name_en, name_ur, province, district | | `lahore`, `faisalabad`, `multan` initially |
| City.latitude / longitude | numeric(9,6), nullable | Approximate city centre; used to request weather (ADR-0013) |
| Market.code, name, city FK, market_type, lat/lon (nullable) | | A mandi; `market_type` e.g. wholesale/retail |
| MarketAlias.alias, source FK, market FK | | As published |

## 2. Sources & raw data

### DataSource
| Field | Type | Notes |
|---|---|---|
| code | slug | `amis`, `pbs`, … |
| name, base_url | text | |
| access_method | enum | api / html / file_download / manual_import |
| expected_interval | interval | From the audit — not assumed |
| delayed_after / stale_after | interval | Freshness thresholds |
| unavailable_after_failures | int | Consecutive failed fetches before "Source unavailable" |
| terms_notes | text | Summary + URL + date read |
| is_active | bool | |

### RawFetch
| Field | Type | Notes |
|---|---|---|
| source | FK | |
| request_url / params | text / json | |
| fetched_at | timestamptz | UTC |
| http_status | int, nullable | |
| file_path | text | Path under `data/raw/` |
| sha256 | char(64), unique per source | Same payload is processed once |
| byte_size, content_type | | |
| publication_date | date, nullable | If the source states it |
| adapter_version | text | |
| status | enum | fetched / parsed / failed |

## 3. Prices

### PriceObservation
| Field | Type | Notes |
|---|---|---|
| id | bigint PK | |
| commodity | FK | |
| market | FK | City derived via market |
| source | FK DataSource | |
| raw_fetch | FK RawFetch | Provenance |
| price_type | enum | `wholesale` (AMIS), `retail` (PBS) — **never mixed** |
| price_date | date | Date the price applies to, as published |
| publication_date | date, nullable | When the source published it, if available |
| fetched_at | timestamptz | Copied from RawFetch for fast queries |
| min_price / max_price / avg_price / fqp_price | numeric(14,4), nullable | As published (AMIS: min/max/FQP; PBS: min/avg/max); no invented values |
| unit_original | text | Exactly as published |
| unit_std | FK Unit | Standardised unit |
| min_price_std / max_price_std / avg_price_std / fqp_price_std | numeric(14,4), nullable | PKR/kg for mass units; unchanged for count units |
| quality_status | enum | `valid`, `suspect`, `invalid` |
| quality_flags | text[] | e.g. `min_gt_max`, `jump_gt_3sigma`, `unit_unconvertible` |
| revision | int | Increments when a source changes a published value (P1) |
| natural key | unique | (source, commodity, market, price_type, price_date, unit_std) — draft |

### PriceObservationRevision (P1)
Previous values + `changed_at` + `raw_fetch` that introduced the change.

## 3b. Weather (ADR-0013) — model input, never a price

### WeatherDaily (`weather_weatherdaily`)
| Field | Type | Notes |
|---|---|---|
| source | FK DataSource | `open_meteo` |
| city | FK City | Coordinates from City.latitude/longitude |
| weather_date | date | Calendar date, Asia/Karachi; only up to yesterday (today is incomplete) |
| temp_max_c / temp_min_c / temp_mean_c | numeric(5,1), nullable | °C as published; null stays null |
| precipitation_mm | numeric(6,1), nullable | Daily sum, mm |
| raw_fetch | FK RawFetch | Payload that supplied the current values (provenance) |
| fetched_at | timestamptz | UTC |
| revision | int | Increments when the source revises a value (older payload stays in the raw zone) |
| natural key | unique | (source, city, weather_date) |

Rejected (logged as IngestionIssue, not stored): temperature outside −30…60 °C, min > max, mean outside min–max
(±0.1), precipitation outside 0…1000 mm. Credit: "Weather data by Open-Meteo.com (CC BY 4.0)".

## 4. Operations

### IngestionRun / JobRun
| Field | Type | Notes |
|---|---|---|
| job_name | text | `ingest_amis`, `regenerate_forecasts`, … |
| source | FK, nullable | |
| mode | enum | backfill / incremental / manual |
| started_at / finished_at | timestamptz | |
| status | enum | running / success / partial / failed / skipped |
| attempts | int | Retries |
| rows_fetched / rows_inserted / rows_updated / rows_unchanged / rows_rejected | int | |
| error_summary | text | |
| log_path | text, nullable | |

### IngestionIssue
Row-level validation problems: run FK, raw_fetch FK, row reference, issue code, message, raw values (json).

## 5. Forecasting

### ModelVersion
| Field | Type | Notes |
|---|---|---|
| name, version | text | e.g. `xgb_global`, `2026-12-05_01` |
| family | text | seasonal_naive / sarima / xgboost / lstm / … |
| stage | enum | candidate / production / archived |
| artifact_path | text | `artifacts/models/...` |
| params, features | json | |
| data_snapshot | text | Hash/id of training data |
| train_start / train_end | date | |
| metrics | json | By horizon: MAE, RMSE, sMAPE/MASE |
| promoted_at / promoted_by | | Explicit promotion record |

### ForecastRun / ForecastPoint
| Field | Type | Notes |
|---|---|---|
| ForecastRun: model_version FK, series key (commodity, market, price_type, unit_std), based_on_last_observation_date, generated_at, status, warnings | | |
| ForecastPoint: run FK, target_date, step, yhat, lower, upper (nullable) | | Predicted values are always labelled as forecasts |

## 6. Freshness (computed, not stored as truth)

| Field | Meaning |
|---|---|
| latest_observation_date | Max `price_date` for the source/series |
| last_successful_fetch_at | Latest successful RawFetch |
| status | fresh / delayed / stale / source_unavailable / no_data (`apps/sources/freshness.py`) |
