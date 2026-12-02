# ML Experiments — Plan & Log

Status: **Problem fixed by data (Sprint 3, ADR-0012); no model trained yet.** The results section stays empty until
Sprint 4 notebooks are executed and reviewed.

## 0. Data facts from notebook 05 (run `20261130T172611Z`) — the problem Sprint 4 solves

| Item | Value |
|---|---|
| Input | notebook-04 panel, 50,823 AMIS wholesale observations, 20 commodity × market series, 2008-01-02 → 2026-11-30 |
| Frequency / target | **weekly (W-WED) mean of FQP, PKR/kg**; empty weeks stay missing |
| Horizons | **1, 2, 4 weeks** served; 8 and 12 evaluated only |
| Training window | 2019-01 → (≈ 410 weeks/series); 2008–2018 Wednesday sample only as an ablation |
| Series in scope | 21 = 7 commodities × 3 cities (ADR-0012 §8, owner 2026-12-02); all with history used in training/evaluation. **Serving gate** passes 16 today; gated off (shown as "forecast unavailable" with the last date): basmati Multan, wheat Multan, sugar Lahore, wheat Lahore, IRRI Lahore (no data) |
| Excluded values | 56 isolated spikes (0.11 %) — kept in the DB, left out of targets |
| Naive weekly MAPE (2023+, median over series) | 4.0 % (h1), 7.3 % (h2), 13.8 % (h4), 24.9 % (h8), 35.6 % (h12) |
| Seasonal-naive (52 w) MAPE | ≈ 46 % at every horizon → weak yardstick because of the trend |
| Groups | perishables (tomato, onion, potato: volatile, strongly seasonal, cities move together) vs staples (rice, sugar, wheat: sticky, trending) — report metrics per group |


## 1. Problem framing (to be confirmed with real data in Sprints 3–4)

- **Unit of forecasting:** one *series* = commodity × market × price type × standard unit (× source).
- **Target:** a published price column (average/modal if published; otherwise a clearly documented derived target
  such as the min–max midpoint, labelled as derived). Decision recorded after the audit.
- **Frequency:** weekly (decided in ADR-0012 from notebook 05). Missing weeks are *not* filled with invented
  prices; models handle gaps explicitly (masks / skipped origins).
- **Horizons:** 1, 2, 4 weeks (served); 8, 12 weeks (evaluated only) — ADR-0012.
- **Approaches:** local (per series) and global (one model across related series with series identifiers).

## 2. Leakage rules (enforced in code + tests)

1. Chronological train / validation / test splits; the test period is never used for tuning.
2. Walk-forward (expanding-window) validation with several origins; metrics aggregated per horizon.
3. Scalers/encoders fit on the training window only, per fold.
4. Features use only information available at forecast time: lags ≥ horizon-appropriate, rolling stats computed
   on shifted data, calendar features (known in advance), holidays from a fixed calendar.
5. Weather (ADR-0013, owner approved 2026-12-02): only observed past weather (lagged), never actual future weather,
   unless we explicitly evaluate with *forecast* weather that would have been available. Sprint 4 runs it as an
   **ablation**: each model with vs without weather features (rainfall / temperature anomalies over the previous
   4/8/12 weeks per city) on the same walk-forward folds; kept only if the error improves.
6. Every model is compared with the naive and seasonal-naive baselines on identical folds.
7. Tests assert that no feature row uses a timestamp later than its forecast origin.

## 3. Metrics

| Metric | Why |
|---|---|
| MAE | Error in PKR — easy to interpret |
| RMSE | Penalises large misses |
| sMAPE | Scale-free comparison across commodities (careful near zero) |
| MASE | Scale-free, relative to the seasonal-naive baseline (< 1 means better than baseline) |
| Interval coverage (P1) | Share of actuals inside prediction intervals vs nominal level |

Reported per model × horizon × series group, with actual-vs-predicted plots. No accuracy claims beyond what the
metrics show; never "100% accurate".

## 4. Model plan

| Model | Priority | Run only if… |
|---|---|---|
| Naive, seasonal naive, moving average | P0 | always |
| ARIMA / SARIMA | P0 (one of) | series long enough for stable estimation; SARIMA needs ≥ 2 seasonal cycles |
| SARIMAX / ETS | P0/P1 | appropriate exogenous data or clear trend/seasonality |
| XGBoost | P0 | enough samples for lag features (global model if per-series data is short) |
| LightGBM | P1 | time permits |
| LSTM or GRU | **P0 (≥ 1 executed)** | enough sequences — likely a global model across series; CPU training |
| LSTM vs GRU comparison | P1 | time permits |
| TCN, N-BEATS/N-HiTS, TFT | P2 | data volume clearly supports them |

## 5. Model tracking and promotion (ADR-0006)

- Each run saves `metadata.json` + metrics under `artifacts/models/<name>/<version>/` and `artifacts/metrics/`.
- Promotion gate: MASE < 1 **with the naive (last value) forecast as the scale** — the stronger baseline here
  (ADR-0012 §6; seasonal naive is also reported) — on the walk-forward folds for the target horizons **and**
  not worse than current production by more than a configured tolerance (e.g. 2% MAE) on the same window.
  Final thresholds recorded in Sprint 4.

## 6. Inference & retraining design

- **Daily inference:** after ingestion, regenerate forecasts for active series using the current production model
  (no retraining).
- **Weekly candidate retraining (P1):** runs only if enough new observations arrived (threshold per frequency)
  and data-quality checks pass; evaluates candidate vs production; promotes only through the gate.
- **Performance trigger (P1, investigate):** rolling realised error of the production model exceeds a threshold
  relative to baseline for N consecutive periods → schedule a candidate retrain.

## 7. Experiment log

| Date | Notebook | Data snapshot | Model | Horizons | Key metrics | Evidence | Notes |
|---|---|---|---|---|---|---|---|
| — | — | — | — | — | — | — | No experiments run yet |
