import { http, HttpResponse } from 'msw'
import { setupServer } from 'msw/node'
import * as F from './fixtures'

const api = (path: string) => `*/api/v1${path}`

// Default handlers: the "no model promoted yet" world (what the real app shows until the Colab run).
export const handlers = [
  http.get(api('/commodities/'), () => HttpResponse.json(F.commodities)),
  http.get(api('/cities/'), () => HttpResponse.json(F.cities)),
  http.get(api('/dashboard/'), () => HttpResponse.json(F.dashboard(false))),
  http.get(api('/forecasts/'), () => HttpResponse.json(F.seriesForecast(false))),
  http.get(api('/forecasts/overview/'), () => HttpResponse.json(F.overview)),
  http.get(api('/health/'), () => HttpResponse.json(F.health(false))),
  http.get(api('/health/data/'), () => HttpResponse.json({ sources: [{ source: 'amis', status: 'fresh', age_days: 1, latest_observation_date: '2026-12-02' }], series: [] })),
  http.get(api('/ingestion/runs/'), () => HttpResponse.json({ runs: [] })),
  http.get(api('/assistant/status/'), () => HttpResponse.json(F.assistantStatus(false))),
  http.post(api('/assistant/query/'), () => HttpResponse.json(F.assistantAnswer)),
  http.get(api('/analytics/report/market/'), () => HttpResponse.json(F.marketReport)),
  http.get(api('/analytics/report/series/'), () => HttpResponse.json(F.seriesReport)),
  http.get(api('/analytics/movers/'), () => HttpResponse.json(F.movers)),
  http.get(api('/analytics/decomposition/'), () => HttpResponse.json(F.decomposition)),
  http.get(api('/analytics/insights/'), () => HttpResponse.json(F.insights)),
  http.get(api('/analytics/trends/'), () => HttpResponse.json({ commodity: 'tomato', market: 'lahore_amis', price_type: 'wholesale', freq: 'W', moving_average_periods: 4, points: [] })),
  http.get(api('/analytics/seasonality/'), () => HttpResponse.json({ commodity: 'tomato', market: 'lahore_amis', price_type: 'wholesale', method: '', months: [], note: 'fewer than 3 full years' })),
  http.get(api('/weather/summary/'), () => HttpResponse.json({ city: 'lahore', source: 'open_meteo', credit: 'Weather data by Open-Meteo.com (CC BY 4.0)', latest_date: null, daily: [], weekly: [], note: 'no weather data for this city yet' })),
]

export const server = setupServer(...handlers)
export { http, HttpResponse, api }
