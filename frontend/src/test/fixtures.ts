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
