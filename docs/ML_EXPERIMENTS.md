# ML Experiments — Plan & Log

Status: **Plan only (Sprint 0).** No data has been collected and no model has been trained. The results
section stays empty until notebooks are executed and reviewed.

## 1. Problem framing (to be confirmed with real data in Sprints 3–4)

- **Unit of forecasting:** one *series* = commodity × market × price type × standard unit (× source).
- **Target:** a published price column (average/modal if published; otherwise a clearly documented derived target
  such as the min–max midpoint, labelled as derived). Decision recorded after the audit.
- **Frequency:** daily only if the source publishes (near-)daily; otherwise weekly. Missing publication days are
  *not* filled with invented prices; models handle gaps explicitly (e.g. step-based horizons on observed dates,
  or a regular calendar with masks).
- **Candidate horizons:** 1, 3, 7, 14 steps — kept only where data length and quality support them.
- **Approaches:** local (per series) and global (one model across related series with series identifiers).

## 2. Leakage rules (enforced in code + tests)

1. Chronological train / validation / test splits; the test period is never used for tuning.
2. Walk-forward (expanding-window) validation with several origins; metrics aggregated per horizon.
3. Scalers/encoders fit on the training window only, per fold.
4. Features use only information available at forecast time: lags ≥ horizon-appropriate, rolling stats computed
   on shifted data, calendar features (known in advance), holidays from a fixed calendar.
5. Weather (P1): only observed past weather (lagged), never actual future weather, unless we explicitly evaluate
   with *forecast* weather that would have been available.
6. Every model is compared with the seasonal-naive baseline on identical folds.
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
- Promotion gate (draft): MASE < 1 vs seasonal naive on the walk-forward folds for the target horizons **and**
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
