import { useMutation, useQuery } from '@tanstack/react-query'
import { apiGet, apiPost } from './client'
import type {
  AssistantAnswer, AssistantStatus, CatalogOverview, City, Commodity, Compare, Dashboard, DataHealth, Decomposition, ForecastOverview, Health, History,
  IngestionRunRow, Insights, Market, MarketReport, ModelRow, Movers, SeriesReport, Seasonality, SeriesForecast, Summary, Trends, WeatherSummary,
} from './types'

// Catalog changes rarely: cache for 10 minutes. Prices update twice a day: 5 minutes is plenty.
const CATALOG = 10 * 60_000
const DATA = 5 * 60_000

export const useCommodities = () =>
  useQuery({ queryKey: ['commodities'], queryFn: () => apiGet<Commodity[]>('/commodities/'), staleTime: CATALOG })
export const useMarkets = () =>
  useQuery({ queryKey: ['markets'], queryFn: () => apiGet<Market[]>('/markets/'), staleTime: CATALOG })
export const useCities = () =>
  useQuery({ queryKey: ['cities'], queryFn: () => apiGet<City[]>('/cities/'), staleTime: CATALOG })

export interface SeriesSel {
  commodity: string
  market: string
}
const ready = (s: SeriesSel) => Boolean(s.commodity && s.market)

export const useSummary = (s: SeriesSel) =>
  useQuery({ queryKey: ['summary', s], queryFn: () => apiGet<Summary>('/analytics/summary/', { ...s }), enabled: ready(s), staleTime: DATA })

export const useHistory = (s: SeriesSel, freq: 'D' | 'W' | 'M', from?: string) =>
  useQuery({
    queryKey: ['history', s, freq, from],
    queryFn: () => apiGet<History>('/prices/history/', { ...s, freq, from }),
    enabled: ready(s), staleTime: DATA,
  })

export const useTrends = (s: SeriesSel, freq: 'W' | 'M', from?: string) =>
  useQuery({
    queryKey: ['trends', s, freq, from],
    queryFn: () => apiGet<Trends>('/analytics/trends/', { ...s, freq, from }),
    enabled: ready(s), staleTime: DATA,
  })

export const useSeasonality = (s: SeriesSel) =>
  useQuery({ queryKey: ['seasonality', s], queryFn: () => apiGet<Seasonality>('/analytics/seasonality/', { ...s }), enabled: ready(s), staleTime: DATA })

export const useInsights = (s: SeriesSel) =>
  useQuery({ queryKey: ['insights', s], queryFn: () => apiGet<Insights>('/analytics/insights/', { ...s }), enabled: ready(s), staleTime: DATA })

export const useMovers = (market: string) =>
  useQuery({ queryKey: ['movers', market], queryFn: () => apiGet<Movers>('/analytics/movers/', { market }), staleTime: DATA })

// The market report reads 18 years of prices for every commodity: the server caches it; keep it for 30 minutes here.
export const useDecomposition = (s: SeriesSel) =>
  useQuery({ queryKey: ['decomposition', s], queryFn: () => apiGet<Decomposition>('/analytics/decomposition/', { ...s }), enabled: ready(s), staleTime: DATA })

export const useMarketReport = (market: string) =>
  useQuery({ queryKey: ['report-market', market], queryFn: () => apiGet<MarketReport>('/analytics/report/market/', { market }), staleTime: 30 * 60_000 })

export const useSeriesReport = (s: SeriesSel) =>
  useQuery({ queryKey: ['report-series', s], queryFn: () => apiGet<SeriesReport>('/analytics/report/series/', { ...s }), enabled: ready(s), staleTime: DATA })

export const useCompare = (params: Record<string, string | undefined>, enabled: boolean) =>
  useQuery({ queryKey: ['compare', params], queryFn: () => apiGet<Compare>('/analytics/compare/', params), enabled, staleTime: DATA })

export const useDataHealth = () =>
  useQuery({ queryKey: ['health-data'], queryFn: () => apiGet<DataHealth>('/health/data/'), staleTime: DATA })

export const useDashboard = (city: string) =>
  useQuery({ queryKey: ['dashboard', city], queryFn: () => apiGet<Dashboard>('/dashboard/', { city }), staleTime: DATA })

export const useForecast = (s: SeriesSel) =>
  useQuery({ queryKey: ['forecast', s], queryFn: () => apiGet<SeriesForecast>('/forecasts/', { ...s }), enabled: ready(s), staleTime: DATA })

export const useForecastOverview = () =>
  useQuery({ queryKey: ['forecast-overview'], queryFn: () => apiGet<ForecastOverview>('/forecasts/overview/'), staleTime: DATA })

export const useModels = () =>
  useQuery({ queryKey: ['models'], queryFn: () => apiGet<{ models: ModelRow[] }>('/models/'), staleTime: DATA })

export const useHealth = () =>
  useQuery({ queryKey: ['health'], queryFn: () => apiGet<Health>('/health/'), staleTime: 60_000 })

export const useIngestionRuns = (limit = 15) =>
  useQuery({ queryKey: ['ingestion-runs', limit], queryFn: () => apiGet<{ runs: IngestionRunRow[] }>('/ingestion/runs/', { limit }), staleTime: 60_000 })

export const useWeather = (city: string) =>
  useQuery({ queryKey: ['weather', city], queryFn: () => apiGet<WeatherSummary>('/weather/summary/', { city }), staleTime: DATA })

export const useCatalogOverview = () =>
  useQuery({ queryKey: ['catalog-overview'], queryFn: () => apiGet<CatalogOverview>('/catalog/overview/'), staleTime: DATA })

export const useAssistantStatus = () =>
  useQuery({ queryKey: ['assistant-status'], queryFn: () => apiGet<AssistantStatus>('/assistant/status/'), staleTime: CATALOG })

export const useAskAssistant = () =>
  useMutation({ mutationFn: (q: { query: string; language?: 'en' | 'ur' }) => apiPost<AssistantAnswer>('/assistant/query/', q) })
