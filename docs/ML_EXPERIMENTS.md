# ML Experiments — Plan & Log

Status (2026-12-10): **Sprint 4 run on snapshot `2026-12-04_be016995`; production = `chronos3_small`** (pretrained
Chronos-3 small, zero-shot), selected on the corrected, leak-free re-run (§7). The first Chronos-3 result of the same
day was invalid (look-ahead through cross-learning) and is kept only as a record.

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
8. Pretrained (foundation) models: one predictor call per origin and no information sharing between series
   (`cross_learning=False`); the context ends at the last observation at or before the origin (tests in
   `test_forecasting_foundation.py`). Added 2026-12-10 after the leak in §7.

## 3. Metrics

| Metric | Why |
|---|---|
| MAE | Error in PKR — easy to interpret |
| RMSE | Penalises large misses |
| sMAPE | Scale-free comparison across commodities (careful near zero) |
| MASE | Scale-free: MAE relative to the **naive (last value)** forecast on the same pairs (< 1 = better than naive; ADR-0012 §6). Seasonal naive is reported as a reference |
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
| 2026-12-04 | 01 | `2026-12-04_be016995` | naive, seasonal naive, MA4 | 1–12 | naive MAE (PKR/kg) h1 5.52, h2 9.09, h4 13.61; MASE vs naive on their own pairs: seasonal naive 7.31 / 4.43 / 2.94, MA4 1.68 / 1.31 / 1.17 (h1 / h2 / h4) | run `20261203T192118Z` (Colab) | 20 series with data, 52 folds, 15 / 21 pass the serving gate; last-year prices are a very weak baseline here |
| 2026-12-09 | 02 | same | ARIMA(1,1,1) + Fourier | 1–12 | MASE 0.989 / 1.011 / 1.028 | `20261209T091122Z` | fails gate (h2, h4) |
| 2026-12-09 | 03 | same | XGBoost: `xgb` / `xgb_weather` / `xgb_from2008` | 1–12 | 0.980 / 1.001 / 1.009; 0.975 / 1.015 / 1.033; **0.991 / 0.968 / 0.946** | `20261209T092013Z` | weather anomalies did not help (ADR-0013 ablation: not kept); 2008–2018 history helped (ADR-0012 §4) |
| 2026-12-09 | 04 | same | GRU, LSTM (global, T4 GPU, 60 epochs) | 1–12 | GRU 1.098 / 1.074 / 1.065; LSTM 1.107 / 1.059 / 1.045 | `20261209T093510Z` | trained and evaluated (Sprint 4 DL criterion); worse than naive - short, noisy weekly series |
| 2026-12-09 | 05 | same | selection | 1, 2, 4 | `xgb_from2008` only gate pass; 95 % bootstrap (origin weeks) of MAE / naive MAE: h1 0.991 [0.961, 1.024], h2 0.968 [0.935, 1.004], h4 0.946 [0.902, 0.992] | `20261209T093812Z` | **promoted** - small gain, significant only at h4 |
| 2026-12-10 | 04c | same | TimesFM 2.5 (zero-shot) | 1–12 | 0.963 / 0.944 / 0.912 | `20261210T080658Z` | valid (TimesFM forecasts each series on its own); passes the gate vs naive; to be re-compared in the 05 re-run |
| 2026-12-10 | 04b | same | Chronos-3 mini / small, Chronos-2 (zero-shot) | 1–12 | ~~small 0.593 / 0.553 / 0.703~~ | `20261210T080346Z` (moved to `exports/ml_runs_superseded/`) | **INVALID - look-ahead.** Chronos-3 forecasts all series of a batch jointly by default (`cross_learning=True`) and a batch held the 4 origins of a fold, so origin t could read weeks t+1..t+3. Chronos-2 (default off) and TimesFM (no such mode) show no such jump. Fixed (`cross_learning=False`, one origin per call); re-run pending |
| 2026-12-10 | 05 | same | selection | 1, 2, 4 | promoted `chronos3_small` on the invalid 04b numbers | `20261210T080816Z` (superseded) | **rolled back** to `xgb_from2008` the same day (`production.json` `forced_reason`); forecasts regenerated (run 3) |
| 2026-12-10 | 04b (re-run) | same | Chronos-3 mini / small, Chronos-2 (zero-shot, one call per origin, `cross_learning=False`) | 1–12 | small **0.946 / 0.913 / 0.870**; mini 0.966 / 0.929 / 0.891; Chronos-2 1.055 / 0.978 / 0.924 (unchanged - it never cross-learned) | `20261210T125345Z`, commit `fbcf816` | 80 % range coverage small 0.81–0.83 (well calibrated). The fix moved Chronos-3 small from 0.59 to 0.95 at h1 - the size of the leak |
| 2026-12-10 | 04c (re-run) | same | TimesFM 2.5 | 1–12 | 0.963 / 0.944 / 0.912 (identical to the first run) | `20261210T125609Z` | |
| 2026-12-10 | 05 (re-run) | same | selection | 1, 2, 4 | **`chronos3_small` promoted** through the gate vs naive and vs `xgb_from2008` re-scored on the same pairs. 95 % bootstrap (origin weeks), MAE ratio vs naive: h1 0.946 [0.922, 0.972], h2 0.913 [0.884, 0.944], h4 0.870 [0.840, 0.903]; vs xgb_from2008: 0.954 [0.929, 0.981], 0.943 [0.915, 0.972], 0.920 [0.889, 0.953]. Plain terms (h1 / h2 / h4): mean abs. error 5.1 / 8.1 / 11.5 PKR/kg, mean % error 5.8 / 9.2 / 13.3 % (naive 6.3 / 10.7 / 16.8 %), within ±10 %: 80.7 / 70.4 / 61.6 % of forecasts | `20261210T125904Z` | best on perishables (tomato h1 14.0 % vs naive 16.1 %); staples ~ naive. Worse than naive (served horizons) on basmati (3 cities, 1.01–1.10), IRRI Faisalabad 1.18, wheat Faisalabad 1.06 / Multan 1.10 -> per-series fallback follow-up. Forecast run 5: 15 served / 6 unavailable / 0 failed |
| 2026-12-12 | — | live DB, read-only | ADR-0015 serving gate (seasons) | — | 41 commodities × 3 cities = 123 series; 99 pass the data gate, 2 out of season, 14 seasonal | scratch preview (not a notebook) | Scope widened by the owner. Re-run of 01 / 03 / 04b / 05 on a new snapshot pending; 05 now writes per-series MASE (`series_metrics.json`) and only series/horizons with MASE < 1 (n ≥ 20) are served - this also hides the basmati / IRRI Faisalabad / wheat horizons noted above. ARIMA, GRU/LSTM, TimesFM, LoRA lost the last selection and are not re-run |
| 2026-12-12 | 04d | `2026-12-04_be016995` (old 20-series scope) | Chronos-2 + LoRA (r 8, 1,000 steps, cut-off 2023-01-04), with / without weather | 1–12 | `chronos2_lora` 1.085 / 0.992 / 0.920; `chronos2_lora_wx` 1.071 / 0.972 / 0.909; Chronos-2 zero-shot on the same pairs 1.055 / 0.978 / 0.924 | `20261212T072840Z`, commit `3321b90` | **fails the gate at h1** (worse than naive); fine-tuning does not beat zero-shot. ~34-35 min training per variant on a T4. Not part of the ADR-0015 re-run |
| 2026-12-12 | 01 | `2026-12-12_2bad52a5` (ADR-0015: 41 commodities, 122 series with data) | baselines | 1–12 | 99 of 123 series pass the serving gate; scorable pairs h1 22,071; naive MAE h1 9.96 / h2 15.62 / h4 23.77 PKR/kg; MA4 1.612 / 1.303 / 1.142 | `20261212T093420Z`, commit `0512720` | leakage check passed |
| 2026-12-12 | 03 | same | XGBoost global (`xgb`, `xgb_weather`, `xgb_from2008`) | 1–12 | all series: `xgb` 0.956 / 0.958 / 0.954; `xgb_weather` 0.958 / 0.961 / 0.955; `xgb_from2008` 0.963 / 0.957 / 0.937. Staple group > 1 at every horizon for all three | `20261212T093659Z` | 740 / 838 / 1,577 s on Colab CPU |
| 2026-12-12 | 04b | same | Chronos-3 mini / small, Chronos-2 (zero-shot) | 1–12 | small **0.900 / 0.878 / 0.830**; mini 0.946 / 0.905 / 0.848; Chronos-2 0.997 / 0.932 / 0.868. Perishable small 0.878 / 0.855 / 0.796; staple small 1.053 / 1.023 / 1.018 (worse than naive) | `20261212T093652Z` | 80 % range coverage small 0.81-0.82. Staples are expected to be hidden by the per-series check. Selection (05) pending |
| 2026-12-12 | 05 | same | selection | 1, 2, 4 | **`chronos3_small` promoted** (all six candidates pass the pooled gate; ranking by mean MASE: chronos3_small 0.869, chronos3_mini 0.900, chronos2 0.932, xgb_from2008 0.953, xgb 0.956, xgb_weather 0.958). Per-series check (MASE < 1, n ≥ 20): **h1 79, h2 89, h4 84 of 119** series pass; e.g. wheat Faisalabad 1.05 and Multan 1.10 in the per-series table (chronos3_small) do not | `20261212T121344Z`, commit `0512720` | ARIMA / GRU-LSTM / TimesFM / LoRA not re-run (ADR-0015). Published 2026-12-12 with `publish_model.py`: forecast run 6 served 77 series (213 points: h1 66, h2 75, h4 72), 44 unavailable, 2 out of season; every served point has MASE < 1 and n ≥ 20 in `series_metrics.json` |
| 2026-12-12 | 04f (local QUICK, not a result) | `2026-12-12_2bad52a5` | TiRex-2 (zero-shot, CPU, no context padding) | 1–8 | last 3 folds only: 0.887 / 0.820 / 0.707 (h1 / h2 / h4); staples 1.09 / 1.04 / 1.04 | local `20261212T134251Z`, not uploaded | smoke test of the new notebook; the full Colab run decides |
| 2026-12-12 | 04e (local QUICK, not a result) | `2026-12-12_2bad52a5` | TimesFM 3.0 (zero-shot, CPU) — **benchmark only** | 1–8 | last 3 folds only: 0.867 / 0.803 / 0.690 (h1 / h2 / h4); staples 1.04 / 1.03 / 1.05 | local `20261212T134518Z`, not uploaded | smoke test; revision `297aa8f81a`; 584 s on CPU incl. ~6 min download; written to `benchmark_predictions.parquet` |
| 2026-12-12 | 04e | `2026-12-12_2bad52a5` | TimesFM 3.0 (zero-shot, T4) — **benchmark only** (non-commercial weights) | 1–12 | **0.930 / 0.902 / 0.851** (h1 / h2 / h4) vs chronos3_small 0.900 / 0.878 / 0.830 on the same pairs; perishable 0.915 / 0.883 / 0.819 (chronos3_small 0.878 / 0.855 / 0.796); staple 1.031 / 1.022 / 1.028 | `20261212T140349Z`, commit `3e3a8e0` | **worse than the production model** at every evaluated horizon overall; 80 % range coverage 0.79 → 0.74 (h1 → h12, slightly narrow); independence check max diff 9.2e-5 (GPU rounding); 360 s on T4; revision `297aa8f81a`. Never a candidate (ADR-0014) |
| 2026-12-12 | 04f | same | TiRex-2 (zero-shot, Colab CPU, no context padding) | 1–12 | **0.927 / 0.915 / 0.879** (h1 / h2 / h4); perishable 0.894 / 0.888 / 0.845; staple 1.158 / 1.081 / 1.067 | `20261212T140508Z`, commit `3e3a8e0` | **worse than chronos3_small (0.900 / 0.878 / 0.830) at every served horizon** - notebook 05 not re-run (it would keep chronos3_small). 80 % range coverage 0.846 / 0.807 / 0.778; independence check max diff 0.011 PKR (batch padding); 1,136 s on CPU; revision `3526361736` |
| 2026-12-12 | 04g (local QUICK, not a result) | `2026-12-12_2bad52a5` | Chronos-2 + LoRA v2 (10 steps, CPU) | 1–8 | smoke test only | local `20261212T150801Z`, not uploaded | pipeline check: 122 series trained from 2015, validation on 103 series, best checkpoint kept; full run on Colab decides |
| 2026-12-12 | 04g | `2026-12-12_2bad52a5` | Chronos-2 + LoRA v2 (all 122 series from 2015, yearly adapters 2023/2024/2025/2026, 8-step loss, best checkpoint on 8 held-out weeks; T4) | 1–12 | **1.008 / 0.930 / 0.866** (h1 / h2 / h4), h12 0.733; same pairs: chronos3_small 0.900 / 0.878 / 0.830 (h12 0.727), zero-shot chronos2 0.997 / 0.932 / 0.868 (h12 0.762); average v2 + chronos3_small 0.925 / 0.888 / 0.835 (diagnostic) | `20261212T182013Z`, commit `a1c4f01` | **does not beat chronos3_small at any served horizon**; about equal to zero-shot Chronos-2 at h2/h4, better only at h12. 80 % range now calibrated: 0.801 / 0.796 / 0.783 (04d: 0.72–0.78). Best validation step 100 for the 2023 and 2026 adapters, 700 for 2024/2025: little left to learn from our prices. ~20–25 min per adapter on T4. Notebook 05 not re-run (it would keep chronos3_small) |
| 2026-12-13 | — (local analysis) | same | weighted ensemble chronos3_small + chronos2_lora_v2 | 1, 2, 4 | weight chosen on the 2023–2024 folds (w = 10 % v2); tested on 2025–2026: 0.9291 / 0.8947 / 0.8274 vs chronos3_small alone 0.9292 / 0.8950 / 0.8287 (0.01–0.16 % better); 50/50 worse (0.9686 / 0.9123 / 0.8379) | scratch script, predictions of 04b and 04g from the bucket | **not worth it**: a negligible gain for two models, a LoRA final fit and new serving code |
| 2026-12-13 | 04h (full run, local CPU, upload disabled) | `2026-12-12_2bad52a5` | chronos3_small + XGBoost correction (stacking, one model per horizon, refit every fold on past target weeks only) | 1–12 | corrected **0.913 / 0.912 / 0.887** vs chronos3_small 0.900 / 0.878 / 0.830 (1.4 / 3.9 / 6.8 % worse); staple 1.109 / 1.160 / 1.188; worse in 2023, 2024, 2025 at every served horizon, 2026 h1 only slightly better (0.927 vs 0.931) | local `20261212T201450Z`, 382 s, 229 of 260 fits corrected | **not worth it** - the correction learns year-specific noise; 80 % range slightly closer to 0.80 (0.816 / 0.797 / 0.797). Top features: lag_1, mom_1, woy_cos, c3_spread |
| 2026-12-13 | 04i | `2026-12-12_2bad52a5` | Chronos-3 small + LoRA (r 8 on q/k/v/o, 1.28 M params, own loop on the model's quantile loss; all series from 2015, yearly adapters, 600 steps, best step on 8 held-out weeks; T4) | 1–12 | **0.909 / 0.880 / 0.826** (h1 / h2 / h4), h8 0.747, h12 0.703 vs zero-shot chronos3_small 0.900 / 0.878 / 0.830, 0.761, 0.727 (error change −1.0 / −0.3 / +0.6 %; +1.9 % at h8, +3.3 % at h12); by year mixed (2023 worse, 2024–2025 slightly better at h4, 2026 equal) | `20261213T070045Z`, commit `6f5a776` | **not worth it at the served horizons** (notebook verdict); best steps 100 / 200 / 100 / **0** (2026 adapter kept the untouched model); 80 % range 0.837 / 0.833 / 0.810 (slightly wide); ~7 min per adapter. The real gain is only at 8–12 weeks (not served) - a lead for later work |
| 2026-12-13 | 04j + 05 | same | **chronos3_small_ens** = 0.7 zero-shot + 0.3 LoRA-tuned Chronos-3 small (weight chosen on 2023–2024) | 1–12 | all folds 0.900 / 0.876 / 0.826 / 0.754 / 0.716 vs zero-shot 0.900 / 0.878 / 0.830 / 0.761 / 0.727; 2025–2026 only 0.9279 / 0.8923 / 0.8254 vs 0.9292 / 0.8950 / 0.8287 | 05 runs `20261213T081132Z` (final fine-tune kept step 0 → identical to zero-shot, not published) and `20261213T103947Z` (fixed 100 steps → adapter saved) | **promoted and published** (forecast run 11). The served adapter's fixed-100-step rule was not itself walk-forward tested |
