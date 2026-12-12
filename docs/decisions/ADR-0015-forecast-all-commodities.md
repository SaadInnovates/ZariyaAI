# ADR-0015 — Forecast every commodity that can be forecast honestly (scope from the catalog, seasons, per-series check)

- **Status:** Accepted (owner decisions 2026-12-12; implementation in progress, Colab re-run pending) · **Date:** 2026-12-12
- **Related:** ADR-0012 (§8 scope and serving gate, §6 promotion gate), ADR-0014 (Colab training), CLAUDE.md rules
  1, 5, 6, 7, 8.

## Context
ADR-0012 §8 limited forecasting to 7 commodities × 3 cities (21 series; 15 served on 2026-12-12). The owner asked for
forecasts of all commodities. A read-only check on 2026-12-12, using the app's weekly code and gate constants, found:
- 41 of the 45 catalog commodities have AMIS wholesale prices at the Lahore, Faisalabad or Multan AMIS market;
- **78 of the 102 extra series already pass the ADR-0012 data gate**; the limit was the scope list, not the data;
- most of the extra failures are seasonal crops (carrot, radish, turnip, guava, pomegranate). They fail the
  "≥ 80 % of the last 104 weeks observed" rule only because AMIS publishes nothing out of season.

The promotion gate (§6) is pooled over all series, so a model that beats the naive forecast on average could still be
worse than "same as last week" on a given new commodity. Showing such a forecast would not be honest.

## Decision (fixed before looking at any new model results)
1. **Scope is database-driven (rule 6).** New field `Commodity.forecast_enabled`, editable in Django Admin. The
   migration turns it on for active commodities with AMIS wholesale prices at a city AMIS market; the catalog seed
   sets it for the same 41 commodities. Series in scope = forecast-enabled commodities × Lahore/Faisalabad/Multan
   AMIS. The ML service reads the scope through the view `v_forecast_scope` (it never reads catalog tables).
   The ADR-0012 list stays as `CORE_COMMODITIES`: the dashboard lists them, XGBoost `commodity_id` and the GRU/LSTM
   one-hot keep their meaning, and models saved before this ADR serve only these (decision 4).
2. **Groups:** vegetables and fruits are *perishable*, other categories *staple* (catalog category).
3. **Seasons** (`pipelines/forecasting/season.py`, leak-free: weeks ≤ the as-of date only):
   - week-of-year = ISO week of the W-WED week end (53 → 52);
   - a week-of-year is **in season** if AMIS published a price in it in ≥ 50 % of the last 8 complete years that have
     any price (at least 3 such years, otherwise the series is treated as all-year);
   - a series with ≤ 44 in-season weeks is **seasonal**;
   - for seasonal series the 80 % coverage rule counts **in-season weeks only**; the 14-day freshness and 300-week
     history rules are unchanged;
   - if no served horizon's target week is in season, the status is **`out_of_season`** with the months
     ("AMIS usually publishes it Nov–Apr"); otherwise only in-season horizons are served (near the season end, e.g.
     1 and 2 weeks).
4. **Per-series accuracy check (owner: "har series alag").** Notebook 05 writes `series_metrics.json` next to the
   winning model: walk-forward MASE and the number of scored pairs per series and horizon, over every pair where the
   model and the naive forecast exist. A horizon of a series is served only if **MASE < 1 with ≥ 20 pairs**. Otherwise it is refused with a
   plain reason ("the model was not better than last week's price for this series", "too few past forecasts to check").
   A model without that file (the current `chronos3_small/2026-12-04_be016995`) serves the core 7 only, as before.
   The pooled promotion gate (§6) is unchanged; this check is an additional serving rule.
5. **Colab re-run of the needed notebooks only (owner):** 01 baselines, 03 XGBoost, 04b foundation zero-shot,
   05 selection, on a new snapshot that contains the full scope (`scope.json`). ARIMA, GRU/LSTM, TimesFM and LoRA lost
   the 2026-12-04/10 selections; they are not re-run (documented in ML_EXPERIMENTS).
6. **Deployment (Sprint 7) moves after the MVP stop (owner, 2026-12-12)**; this ADR is the remaining MVP work.

## Consequences
- About 99 of 123 series pass the data gate on 2026-12-12 (read-only preview); how many are served depends on the
  per-series check after the Colab run. No served forecast is worse than the naive forecast on its own series.
- New status `out_of_season` across the ML API (409), Django (`SeriesForecastStatus`), the frontend and the assistant.
- A catalog-seed reload overwrites Admin edits of `forecast_enabled` (as for every seeded field).
- Until a model with `series_metrics.json` is promoted, the new commodities show "not evaluated with the current
  model yet". This is the honest default; nothing breaks.
- Thresholds (0.5, 8 years, 44 weeks, 20 pairs) are in `pipelines/forecasting/config.py`; changing them needs an
  update to this ADR.
