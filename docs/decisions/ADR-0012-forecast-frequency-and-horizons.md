# ADR-0012 — Forecast frequency, horizons, target and eligible series

- **Status:** Accepted — owner approved 2026-12-02 with one change to §8 (all three cities in scope, forecasts
  served only where the data is current) · **Date:** 2026-11-30, revised 2026-12-02
- **Evidence:** `notebooks/data_engineering/05_feature_engineering_and_eda.ipynb`, run folder
  `artifacts/notebook_runs/05_feature_engineering_and_eda/<run>/` (files named below), input = notebook-04 panel
  `data/processed/amis_wholesale_daily.parquet` (run `20261130T150131Z`, 50,823 observed values, 2008-01-02 → 2026-11-30).

## Context
Sprint 4 needs a fixed forecasting problem before any model is trained, so that results cannot steer the problem
definition. What the data shows (notebook 05):

1. **Cadence.** Since 2019 AMIS publishes Monday–Saturday on 96–98 % of dates, **Sundays on only 40 %**
   (`weekday_profile.csv`), plus Eid closures. 2008–2018 is a **Wednesday sample** by design (ADR-0011).
2. **Volatility splits the commodities in two** (`volatility.csv`): perishables (tomato, onion, potato) move a
   median 2–6 % per day (p90 9–19 %) and 6–18 % per week; staples (basmati, IRRI rice, sugar, wheat) are
   unchanged on 50–98 % of days and move ~0–1 % per week.
3. **Seasonality** (`seasonal_profile.csv`, full years only): strong for perishables — potato index 49 (Feb) → 150
   (Nov), tomato 46 (May) → 153 (Nov), onion 72 (May) → 135 (Nov); weak (9–18 index points) for staples.
   Strong upward trend 2019 → 2025 (yearly mean +2 % to +19 % per year).
4. **Weekly definition check** (`weekly_definition_check.csv`, 2019+): Wednesday value vs weekly mean differ by a
   median 0–0.5 % for staples but **3–7 % (p90 10–23 %) for perishables** — so the Wednesday-only 2008–2018 history
   is a noisier version of the weekly mean for perishables.
5. **Naive-forecast difficulty** (`naive_errors.csv`, evaluated 2023-01-01 onwards, median over series):
   weekly naive MAPE 4.0 % (1 week), 7.3 % (2), 13.8 % (4), 24.9 % (8), 35.6 % (12); tomato 15 / 25 / 39 / 58 / 67 %.
   **Seasonal naive (same week last year) is far worse: 46 % at every horizon**, because of the strong trend.
6. **Market behaviour** (`market_correlation.csv`): weekly changes of perishables are highly correlated across the
   three cities (0.63–0.93); staples much less (0.03–0.55), mostly because their prices are sticky.
7. **Data errors:** 56 isolated one-value spikes (0.11 %; e.g. onion Faisalabad 2022-12-30: 175 → 47.5 → 182.5
   PKR/kg; wheat Multan 2026-08-01: 87.25 → 9.37 → 87.25). Of notebook 03's 1,650 robust-z "jumps", 46 are such
   spikes, 319 are small moves (< 10 %) in sticky series that the z-score over-flags, and 1,285 are real market moves
   (`jump_rule_comparison.csv`).

## Decision
1. **Frequency: weekly.** One value per series per week ending **Wednesday** (`W-WED`) = mean of the observed days in
   that week (`zariya_common.analytics.series.resample`). Weeks without observations stay missing — never filled
   with invented prices; models must handle them (mask / skip origins).
   *No daily forecasts in the MVP:* Sunday/Eid gaps make the daily grid irregular, day-to-day changes of perishables
   are mostly noise for the users' decisions, and daily analytics (history, changes, moving averages) already cover
   the "what is happening now" need.
2. **Horizons: 1, 2 and 4 weeks** are served by the product. **8 and 12 weeks** are evaluated in the Sprint 4
   notebooks only and served later only if they beat the naive baseline clearly (naive MAPE is already 25–36 % there).
   **Revised 2026-12-13 (owner decision):** 8 and 12 weeks are now served. The production model (zero-shot
   Chronos-3 small) beats naive clearly there: MASE 0.761 / 0.727 over 20,723 / 20,119 walk-forward pairs (notebook 05,
   snapshot `2026-12-12_2bad52a5`), 80 % range held 81.7 % / 83.0 %. The promotion gate still decides on 1 / 2 / 4
   weeks (`config.GATE_HORIZONS`); 8 / 12 weeks are shown only for series that pass their own per-series check
   (MASE < 1, n ≥ 20, ADR-0015): 79 / 81 of 120 series. The UI shows them apart, as "further ahead · a rough guide".
   Added to the production model's files by `scripts/extend_served_horizons.py` from existing results (no refit);
   a model without them simply serves 1 / 2 / 4 weeks.
3. **Target:** AMIS **FQP** ("fair quality price") in PKR/kg, wholesale (`representative_price`). Min/max are kept for
   display and as possible features. Retail (PBS) is never mixed in.
4. **Training window:** **2019-01 onwards** (≈ 410 weeks per series) is the primary training data. The 2008–2018
   Wednesday sample is used (a) for the seasonal profiles and (b) as an *ablation* in Sprint 4 ("does extra, noisier
   history help?") — adopted only if it improves walk-forward error.
5. **Evaluation:** walk-forward with expanding window, origins from 2023-01 onwards (covers the 2023 price shock and
   later regime), metrics per horizon and per commodity group (perishables vs staples).
6. **Baselines and the promotion gate:** every model is compared with **both** naive (last value) and seasonal naive
   (52 weeks). Because seasonal naive is a weak yardstick here, the gate uses the **stronger baseline: MASE < 1 with
   the naive forecast as the scale**, per horizon, on the same folds. (Updates the draft gate in ML_EXPERIMENTS §5 /
   ADR-0006.)
7. **Isolated spikes** are excluded from training targets and from all analytics statistics; their raw values stay
   in the database unchanged and are marked in the daily history (`isolated_spike: true`).
> **Superseded in part by ADR-0015 (2026-12-12):** the scope is now every catalog commodity with
> `forecast_enabled`, the coverage rule counts in-season weeks for seasonal series, and each series needs its own
> MASE < 1. The 7 commodities below remain the "core" list.

8. **Series in scope: every forecast commodity × all three cities (Lahore, Faisalabad, Multan)** — owner decision
   2026-12-02. Onion, tomato, potato, basmati super, IRRI rice, sugar, wheat × 3 cities = **21 series**.
   - **Training / evaluation:** every in-scope series with history is used (global models learn from all of them);
     metrics are reported per series, so stale series are visible in the results.
   - **Serving gate** (fixed before modelling, `forecast_eligibility.csv`, re-evaluated before every retraining *and*
     at serving time): a forecast is shown only if the series' last observation is ≤ 14 days old, it has ≥ 300 weeks
     with data and ≥ 80 % of the last 104 weeks observed. Otherwise the API/UI returns no forecast with the reason
     "forecast unavailable: no AMIS price since <date>" (or "no AMIS data for this market"). A series that resumes
     publishing switches on automatically once it passes the gate — no code change.
   - **Status on 2026-11-30 data:** 16 pass (onion, tomato, potato × 3 cities; basmati Faisalabad / Lahore; IRRI
     Faisalabad / Multan; sugar Faisalabad / Multan; wheat Faisalabad). Gated off: basmati Multan (last 2026-08-08),
     wheat Multan (last 2026-08-02), sugar Lahore (last 2022-07-20), wheat Lahore (73 weeks, last 2020-05-09),
     IRRI Lahore (AMIS publishes no data). All stay available as history.
   - Never forecast a gated-off series from stale data or by borrowing another city's prices: staples' weekly changes
     correlate only 0.03–0.55 across cities, so such a forecast would not be evidence-based.
   - Potato series have long seasonal gaps (up to ~200 days) — eligible, but Sprint 4 must report their fold coverage.
   - The 34 Tier A commodities (added 2026-11-30) are evaluated against the same gate after their reprocess finishes;
     until then they have ~2 years of history and do not pass the 300-week rule.

## Consequences
- Sprint 4 builds weekly feature tables (lags in weeks, rolling stats on shifted data, week-of-year, series and
  commodity identifiers for global models) on ~410 × 16–21 series-weeks — enough for XGBoost and a small global GRU/LSTM
  on CPU, too little for large deep models (P2 models likely skipped, documented).
- The UI shows forecasts as "week ending <Wednesday>" values, next to the latest *daily* observation and its date.
- The serving gate runs before every retraining and at serving time; a series that stops publishing drops out
  automatically and comes back when publishing resumes. The forecast API needs an explicit "unavailable + reason"
  response (Sprint 4) and the UI a matching state (Sprint 5).
