// TEST FIXTURES ONLY — synthetic API answers used by the Vitest suite through MSW. Never imported by the app.
import type { Dashboard, ForecastBlock, ForecastOverview, Health, SeriesForecast } from '../api/types'

export const commodities = [
  { code: 'tomato', name_en: 'Tomato', name_ur: 'ٹماٹر', category: 'vegetable', default_unit: 'pkr_per_kg', forecast_enabled: true, group: 'perishable' as const },
  { code: 'onion', name_en: 'Onion', name_ur: 'پیاز', category: 'vegetable', default_unit: 'pkr_per_kg', forecast_enabled: true, group: 'perishable' as const },
  { code: 'sugar', name_en: 'Sugar', name_ur: 'چینی', category: 'staple', default_unit: 'pkr_per_kg', forecast_enabled: true, group: 'staple' as const },
  { code: 'okra', name_en: 'Okra (lady finger)', name_ur: 'بھنڈی توری', category: 'vegetable', default_unit: 'pkr_per_kg', forecast_enabled: true, group: 'perishable' as const },
  { code: 'chicken_broiler_live', name_en: 'Chicken broiler (live)', name_ur: 'برائلر مرغی', category: 'poultry', default_unit: 'pkr_per_kg', forecast_enabled: false, group: 'staple' as const },
]
export const cities = [
  { code: 'lahore', name_en: 'Lahore', name_ur: 'لاہور', province: 'Punjab' },
  { code: 'multan', name_en: 'Multan', name_ur: 'ملتان', province: 'Punjab' },
  { code: 'faisalabad', name_en: 'Faisalabad', name_ur: 'فیصل آباد', province: 'Punjab' },
]

export const forecastBlock: ForecastBlock = {
  generated_at: '2026-12-02T15:00:00Z',
  model: { name: 'test_model', version: 'v1', family: 'xgboost', trained_until: '2026-11-18', metrics_by_horizon: { '1': { mase: 0.81, mae: 4.2 } } },
  origin_week: '2026-12-02', based_on_last_observation_date: '2026-12-02',
  points: [
    { horizon: 1, target_week: '2026-12-09', yhat: 111.1 },
    { horizon: 2, target_week: '2026-12-16', yhat: 112.2 },
    { horizon: 4, target_week: '2026-12-30', yhat: 114.4 },
  ],
  warnings: [],
}

export function dashboard(withForecast: boolean): Dashboard {
  return {
    city: 'lahore', city_name_en: 'Lahore', city_name_ur: 'لاہور', market: 'lahore_amis', generated_at: '2026-12-03T05:00:00Z',
    items: [
      {
        commodity: 'tomato', name_en: 'Tomato', name_ur: 'ٹماٹر', market: 'lahore_amis', unit: 'pkr_per_kg',
        latest: { date: '2026-12-02', price: 105.5 }, change_7d: { from_date: '2026-11-25', abs_change: 3.5, pct_change: 3.43 },
        freshness: { status: 'fresh', age_days: 1, latest_observation_date: '2026-12-02', source: 'amis' },
        forecast: withForecast ? { status: 'served', reason: '', forecast: forecastBlock }
          : { status: 'no_forecast', reason: 'the last forecast run failed: no production model: nothing has passed the promotion gate yet', forecast: null },
      },
      {
        commodity: 'onion', name_en: 'Onion', name_ur: 'پیاز', market: 'lahore_amis', unit: 'pkr_per_kg',
        latest: { date: '2026-11-20', price: 80 }, change_7d: { from_date: null, abs_change: null, pct_change: null },
        freshness: { status: 'stale', age_days: 13, latest_observation_date: '2026-11-20', source: 'amis' },
        forecast: { status: 'unavailable', reason: 'no AMIS price since 2026-11-20', forecast: null },
      },
      {
        commodity: 'sugar', name_en: 'Sugar', name_ur: 'چینی', market: 'lahore_amis', unit: 'pkr_per_kg',
        latest: null, change_7d: null, freshness: null,
        forecast: { status: 'unavailable', reason: 'no AMIS data for this market', forecast: null },
      },
    ],
  }
}

export function seriesForecast(served: boolean): SeriesForecast {
  return {
    commodity: 'tomato', market: 'lahore_amis', unit: 'pkr_per_kg', source: 'amis',
    status: served ? 'served' : 'no_forecast',
    reason: served ? '' : 'the last forecast run failed: no production model: nothing has passed the promotion gate yet',
    last_observation_date: '2026-12-02', forecast: served ? forecastBlock : null,
    actual: [{ week_end: '2026-11-25', price: 102, n_obs: 6 }, { week_end: '2026-12-02', price: 105, n_obs: 6 }],
    actual_note: 'weekly mean (W-WED) of observed days; isolated spikes excluded',
  }
}

export const overview: ForecastOverview = {
  production_model: null,
  last_run: { id: 1, started_at: '2026-12-02T15:00:00Z', finished_at: '2026-12-02T15:00:05Z', status: 'failed', model: null, n_served: 0, n_unavailable: 0, n_failed: 0, error_summary: 'no production model' },
  series: [{ commodity: 'tomato', market: 'lahore_amis', status: 'no_forecast', reason: 'no production model', last_observation_date: null, forecast: null }],
}

/** ADR-0015: a served series, a seasonal one out of season and one refused by the per-series check. */
export const overviewAll: ForecastOverview = {
  production_model: null,
  last_run: { id: 2, started_at: '2026-12-12T15:00:00Z', finished_at: '2026-12-12T15:01:00Z', status: 'success', model: null, n_served: 1, n_unavailable: 2, n_failed: 0, error_summary: '' },
  series: [
    { commodity: 'tomato', market: 'lahore_amis', name_en: 'Tomato', category: 'vegetable', group: 'perishable', status: 'served', reason: '', last_observation_date: '2026-12-02', forecast: forecastBlock },
    { commodity: 'okra', market: 'faisalabad_amis', name_en: 'Okra (lady finger)', category: 'vegetable', group: 'perishable', status: 'out_of_season', reason: 'out of season: AMIS usually publishes it Feb–Nov', last_observation_date: '2026-11-25', forecast: null },
    { commodity: 'sugar', market: 'multan_amis', name_en: 'Sugar', category: 'sugar', group: 'staple', status: 'unavailable', reason: "the model was not better than last week's price for this series in past weeks", last_observation_date: '2026-12-02', forecast: null },
  ],
}

export function health(mlDown: boolean): Health {
  return {
    status: 'degraded', checked_at: '2026-12-03T05:00:00Z', database: 'ok',
    ml_service: mlDown ? { status: 'unavailable', model_loaded: null, model: null } : { status: 'degraded', model_loaded: false, model: null },
    ingestion_last_runs: {}, forecast_last_run: null,
  }
}

// AI analyst (test-only fixtures: shapes of ai.schemas.AnalystAnswer)
export const assistantStatus = (llm: boolean) => ({
  llm_configured: llm, model: llm ? 'groq:test-model' : null, tracing: false, prompt_version: 'test', mode: llm ? 'llm' : 'template',
})

export const assistantAnswer = {
  text: 'Tomato in Lahore: Rs 105.50 per kg (wholesale), observed 2 Dec 2026 · AMIS Punjab.',
  language: 'en', mode: 'template', model: null, prompt_version: 'test', numbers_verified: true,
  flags: { has_actuals: true, has_forecast: true },
  tools_used: [{ name: 'get_latest_price', args: { commodity: 'tomato', city: 'lahore', price_type: 'wholesale' }, planned_by: 'rules' }],
  facts: [
    { kind: 'actual', label: 'Tomato · Lahore', value: 105.5, unit: 'PKR per kg', date: '2026-12-02', source: 'AMIS Punjab', freshness: 'fresh', age_days: 1, note: 'wholesale' },
    { kind: 'forecast', label: 'Tomato · Lahore · 1 wk ahead', value: 98.25, unit: 'PKR per kg', date: '2026-12-09', source: 'Zariya forecast', freshness: null, age_days: null, note: 'model chronos3_small; from prices up to 2 Dec 2026' },
  ],
}

export const assistantAnswerUrdu = {
  ...assistantAnswer, language: 'ur', facts: [], tools_used: [],
  text: 'لاہور میں ٹماٹر کی تازہ ترین قیمت 105.50 روپے فی کلو ہے۔',
}

export const movers = {
  market: 'lahore_amis', price_type: 'wholesale' as const, note: '',
  rows: [
    { commodity: 'tomato', name_en: 'Tomato', name_ur: 'ٹماٹر', category: 'vegetable', source: 'amis', latest: { date: '2026-12-02', price: 105.5 },
      change_pct: { '7d': 12.4, '30d': -3.1, '365d': 20.0 }, week52: { low: 60, high: 180, n_obs: 300, position: 38.0 }, freshness: { status: 'fresh' as const, age_days: 1 } },
    { commodity: 'onion', name_en: 'Onion', name_ur: 'پیاز', category: 'vegetable', source: 'amis', latest: { date: '2026-12-02', price: 80.0 },
      change_pct: { '7d': -6.5, '30d': 2.0, '365d': null }, week52: { low: 50, high: 120, n_obs: 300, position: 43.0 }, freshness: { status: 'fresh' as const, age_days: 1 } },
    { commodity: 'wheat', name_en: 'Wheat', name_ur: 'گندم', category: 'grain', source: 'amis', latest: { date: '2026-08-02', price: 90.0 },
      change_pct: { '7d': 30.0, '30d': null, '365d': null }, week52: { low: 80, high: 95, n_obs: 100, position: 66.0 }, freshness: { status: 'stale' as const, age_days: 132 } },
  ],
}

export const insights = {
  commodity: 'tomato', market: 'lahore_amis', price_type: 'wholesale' as const, source: 'amis', unit: 'pkr_per_kg',
  freshness: { status: 'fresh' as const, age_days: 1, latest_observation_date: '2026-12-02', source: 'amis' },
  history: { first_date: '2008-01-02', last_date: '2026-12-02', n_obs: 4000, all_time_low: 8, all_time_low_date: '2009-03-04', all_time_high: 400, all_time_high_date: '2023-09-10' },
  position: { years: 5, latest_date: '2026-12-02', latest: 105.5, percentile: 72.4, window_from: '2021-12-03', n_obs: 1700, low: 30, low_date: '2022-04-01', high: 400, high_date: '2023-09-10', median: 90 },
  same_month: { month: 12, rank: 2, n_years: 3, vs_past_mean_pct: 8.2, years: [
    { year: 2024, mean: 90, n_obs: 26, to_date: false }, { year: 2025, mean: 110, n_obs: 26, to_date: false }, { year: 2026, mean: 105.5, n_obs: 2, to_date: true }] },
  year_month: [{ year: 2025, month: 12, mean: 110, n_obs: 26, index: 130.5 }, { year: 2026, month: 1, mean: 70, n_obs: 26, index: 80.1 }],
  volatility: { by_year: [{ year: 2025, volatility_pct: 9.5, n_moves: 52 }, { year: 2026, volatility_pct: 14.2, n_moves: 48 }],
    recent: { weeks: 52, volatility_pct: 14.2, n_moves: 52, typical_pct: 9.0, ratio: 1.58 } },
  isolated_spikes_excluded: 1, method: {},
}

const months = (peak: number) => Array.from({ length: 12 }, (_, i) => ({ month: i + 1, index: i + 1 === peak ? 140 : 95 }))
export const marketReport = {
  market: 'lahore_amis', price_type: 'wholesale', latest_observation_date: '2026-12-02', generated_for: '2026-12-03', method: {},
  commodities: [
    { commodity: 'tomato', name_en: 'Tomato', name_ur: 'ٹماٹر', category: 'vegetable', source: 'amis', latest: { date: '2026-12-02', price: 105.5 }, first_date: '2008-01-02', n_obs: 3000, freshness: 'fresh' as const,
      seasonal: { months: months(11), n_years: 18, dearest_month: 11, cheapest_month: 5, swing_pct: 104 }, growth_5y_pct: 12.8, growth_10y_pct: 11.7, volatility_3y_pct: 19.2, volatility_weeks: 156 },
    { commodity: 'onion', name_en: 'Onion', name_ur: 'پیاز', category: 'vegetable', source: 'amis', latest: { date: '2026-12-02', price: 80 }, first_date: '2008-01-02', n_obs: 3000, freshness: 'fresh' as const,
      seasonal: { months: months(12), n_years: 18, dearest_month: 12, cheapest_month: 5, swing_pct: 65 }, growth_5y_pct: 24.6, growth_10y_pct: 14.9, volatility_3y_pct: 11.7, volatility_weeks: 156 },
  ],
  correlation: { commodities: ['onion', 'tomato'], since: '2021-12-03', matrix: [[1, 0.08], [0.08, 1]] },
}

export const seriesReport = {
  commodity: 'tomato', market: 'lahore_amis', price_type: 'wholesale' as const, source: 'amis', unit: 'pkr_per_kg',
  freshness: { status: 'fresh' as const, age_days: 1, latest_observation_date: '2026-12-02', source: 'amis' },
  storage: [1, 2, 3, 6].flatMap((hold) => Array.from({ length: 12 }, (_, i) => ({ month: i + 1, hold, mean_pct: i === 3 ? 120 : -5, median_pct: i === 3 ? 110 : -4, share_up: i === 3 ? 100 : 40, n_years: 16 }))),
  yearly: [{ year: 2025, mean: 60, min: 20, max: 90, n_obs: 350 }, { year: 2026, mean: 70, min: 21, max: 270, n_obs: 330 }],
  drawdown: { points: [{ week_end: '2026-11-25', price: 70, peak: 270, drawdown_pct: -74.1 }], worst_pct: -89, worst_week: '2019-03-13', current_pct: -74.1 },
  moves: { n: 824, bins: [{ from: null, to: -30, count: 10 }, { from: -30, to: 0, count: 400 }, { from: 0, to: 30, count: 404 }, { from: 30, to: null, count: 10 }], percentiles: { p5: -19, p25: -5, p50: 0, p75: 7, p95: 21 }, share_up: 44.4, share_flat: 15.3 },
  cities: { markets: ['lahore_amis', 'multan_amis'], points: [{ week_end: '2026-11-25', lahore_amis: 70, multan_amis: 60 }],
    summary: [{ market: 'lahore_amis', mean: 53, share_cheapest_pct: 2, mean_gap_vs_cheapest_pct: 19.4, weeks_compared: 111 }, { market: 'multan_amis', mean: 46, share_cheapest_pct: 98, mean_gap_vs_cheapest_pct: 0.4, weeks_compared: 111 }] },
  min_max_spread: { points: [{ month: '2026-11-01', spread_pct: 8.1 }], median_pct: 7.5 },
  method: {},
}

export const decomposition = {
  commodity: 'tomato', market: 'lahore_amis', price_type: 'wholesale' as const, source: 'amis', unit: 'pkr_per_kg',
  freshness: { status: 'fresh' as const, age_days: 1, latest_observation_date: '2026-12-02', source: 'amis' },
  ok: true, note: null, weeks: 260, bridged_weeks: 2, from: '2021-12-08', to: '2026-12-02',
  trend_strength: 0.71, seasonal_strength: 0.64, seasonal_range: 82.4,
  points: [
    { week_end: '2026-11-25', price: 90, trend: 95, seasonal: -8, remainder: 3, bridged: false },
    { week_end: '2026-12-02', price: null, trend: 96, seasonal: -6, remainder: 0, bridged: true },
  ],
  method: '',
}
