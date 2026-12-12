// Types of the Django public API /api/v1 (docs/ARCHITECTURE.md §5.1). Dates are ISO strings (YYYY-MM-DD).

export type FreshnessStatus = 'fresh' | 'delayed' | 'stale' | 'source_unavailable' | 'no_data'

export interface Freshness {
  status: FreshnessStatus
  age_days: number | null
  latest_observation_date: string | null
  source?: string
}

export interface Commodity {
  code: string
  name_en: string
  name_ur: string
  category: string
  default_unit: string
  /** In the forecast scope (ADR-0015; set in Django Admin). */
  forecast_enabled?: boolean
  group?: 'perishable' | 'staple'
}

export interface Market {
  code: string
  name: string
  city: string
  market_type: string
}

export interface City {
  code: string
  name_en: string
  name_ur: string
  province: string
}

export interface SeriesLabel {
  commodity: string
  market: string
  price_type: 'wholesale' | 'retail'
  source: string
  unit: string
}

export interface DailyPoint {
  date: string
  price: number | null
  min: number | null
  max: number | null
  quality_status: string
  isolated_spike: boolean
}

export interface PeriodPoint {
  period_end?: string
  period_start?: string
  price: number | null
  n_obs: number
}

export interface History extends SeriesLabel {
  freq: 'D' | 'W' | 'M'
  points: Array<DailyPoint | PeriodPoint>
  note: string
}

export interface Change {
  from_date: string | null
  from_value: number | null
  to_date: string | null
  to_value: number | null
  abs_change: number | null
  pct_change: number | null
}

export interface Summary extends SeriesLabel {
  latest: { date: string; price: number | null }
  freshness: Freshness
  changes: Record<'7d' | '30d' | '365d', Change>
  moving_average: { '7d': number | null; '30d': number | null }
  last_365d: { min: number | null; min_date: string; max: number | null; max_date: string; mean: number | null; n_obs: number }
  coverage: { first_date: string; last_date: string; n_obs: number; share_days_observed: number; longest_gap_days: number }
  isolated_spikes_excluded: number
}

export interface TrendPoint extends PeriodPoint {
  pct_change: number | null
  moving_average: number | null
  yoy_pct: number | null
}

export interface Trends extends SeriesLabel {
  freq: 'W' | 'M'
  moving_average_periods: number
  points: TrendPoint[]
}

export interface Seasonality extends SeriesLabel {
  method: string
  months: Array<{ month: number; index_mean: number | null; index_min: number | null; index_max: number | null; n_years: number }>
  note: string | null
}

export interface CompareMember extends SeriesLabel {
  id: string
  latest: { date: string; price: number | null }
  freshness: Freshness
}

export interface Compare {
  freq: 'D' | 'W' | 'M'
  series: CompareMember[]
  points: Array<Record<string, string | number | null>>
}

export interface DataHealth {
  sources: Array<{ source: string; status: FreshnessStatus; age_days: number | null; latest_observation_date: string | null }>
  series: Array<{ source: string; commodity: string; market: string; price_type: string; latest_observation_date: string | null; age_days: number | null; status: FreshnessStatus }>
}

// ------------------------------------------------------------------ forecasts (Sprint 5)

export type ForecastStatus = 'served' | 'unavailable' | 'out_of_season' | 'failed' | 'no_forecast'

export interface ForecastPoint {
  horizon: number
  target_week: string
  yhat: number
  /** 80 % range (10 % and 90 % quantiles); null for models that give a single number */
  lower?: number | null
  upper?: number | null
}

export interface ForecastModel {
  name: string
  version: string
  family: string | null
  trained_until: string | null
  metrics_by_horizon: Record<string, { mase?: number; mae?: number; rmse?: number; smape?: number }> | null
  /** walk-forward check of THIS series (ADR-0015); absent for models without a per-series file */
  series_metrics?: Record<string, { mase: number; n: number }> | null
  series_evaluated?: number | null
  series_min_checks?: number
  /** share of past actual prices that fell inside the 80 % range, per horizon (walk-forward) */
  interval_coverage?: { level: number; by_horizon: Record<string, number> } | null
}

export interface ForecastBlock {
  generated_at: string
  model: ForecastModel | null
  origin_week: string
  based_on_last_observation_date: string
  points: ForecastPoint[]
  warnings: string[]
}

export interface SeriesForecast {
  commodity: string
  market: string
  unit: string
  source: string
  status: ForecastStatus
  reason: string
  last_observation_date: string | null
  forecast: ForecastBlock | null
  actual: Array<{ week_end: string; price: number | null; n_obs: number }>
  actual_note: string
}

export interface ModelRow {
  name: string
  version: string
  family: string
  stage: 'candidate' | 'production' | 'archived'
  horizons: number[]
  metrics_by_horizon: Record<string, { mase?: number; mae?: number }>
  data_snapshot: string
  trained_until: string | null
  promoted_at: string | null
  code_commit: string
}

export interface ForecastRunRow {
  id: number
  started_at: string
  finished_at: string | null
  status: 'running' | 'success' | 'partial' | 'failed'
  model: string | null
  n_served: number
  n_unavailable: number
  n_failed: number
  error_summary: string
}

export interface ForecastOverview {
  production_model: ModelRow | null
  last_run: ForecastRunRow | null
  series: ForecastOverviewRow[]
}

export interface ForecastOverviewRow {
  commodity: string
  market: string
  name_en?: string
  name_ur?: string
  category?: string
  group?: 'perishable' | 'staple'
  status: ForecastStatus
  reason: string
  last_observation_date: string | null
  forecast: ForecastBlock | null
}

export interface DashboardItem {
  commodity: string
  name_en: string
  name_ur: string
  market: string
  unit: string
  latest: { date: string; price: number | null } | null
  change_7d: { from_date: string | null; abs_change: number | null; pct_change: number | null } | null
  freshness: Freshness | null
  forecast: { status: ForecastStatus; reason: string; forecast: ForecastBlock | null } | null
}

export interface Dashboard {
  city: string
  city_name_en: string
  city_name_ur: string
  market: string
  items: DashboardItem[]
  generated_at: string
}

export interface Health {
  status: 'ok' | 'degraded'
  checked_at: string
  database: 'ok' | 'unavailable'
  ml_service: { status: string | null; model_loaded: boolean | null; model: { name: string; version: string; family: string } | null }
  ingestion_last_runs: Record<string, { status: string; started_at: string; finished_at: string | null }>
  forecast_last_run: ForecastRunRow | null
}

export interface IngestionRunRow {
  id: number
  job_name: string
  source: string | null
  mode: string
  status: 'running' | 'success' | 'partial' | 'failed'
  started_at: string
  finished_at: string | null
  rows_fetched: number
  rows_inserted: number
  rows_updated: number
  rows_unchanged: number
  rows_rejected: number
  error_summary: string
}

export interface WeatherSummary {
  city: string
  source: string
  credit: string
  latest_date: string | null
  normal_period?: string
  daily: Array<{ date: string; temp_max_c: number | null; temp_min_c: number | null; temp_mean_c: number | null; precipitation_mm: number | null }>
  weekly: Array<{ week_end: string; temp_mean_c: number | null; temp_normal_c: number | null; temp_anomaly_c: number | null; precip_mm: number | null; precip_normal_mm: number | null }>
  note: string
}

export interface CatalogOverview {
  commodities: { active: number; total: number }
  markets: { active: number; total: number }
  cities: number
  sources: Array<{ code: string; name: string; is_active: boolean; latest_observation_date: string | null }>
  price_observations: Record<string, number>
  weather_days: number
  models: Record<string, number>
  forecast_runs: number
  admin_url: string
}

// AI market analyst (POST /assistant/query/, GET /assistant/status/) — mirrors ai.schemas.AnalystAnswer
export interface AssistantFact {
  kind: 'actual' | 'forecast' | 'statistic'
  label: string
  value: number | null
  unit: string
  date: string | null
  source: string | null
  freshness: FreshnessStatus | null
  age_days: number | null
  note: string | null
}

export interface AssistantAnswer {
  text: string
  language: 'en' | 'ur'
  mode: 'llm' | 'template' | 'clarify' | 'error'
  facts: AssistantFact[]
  tools_used: Array<{ name: string; args: Record<string, unknown>; planned_by: 'llm' | 'rules' }>
  flags: Record<string, boolean>
  model: string | null
  prompt_version: string | null
  numbers_verified: boolean
}

export interface AssistantStatus {
  llm_configured: boolean
  model: string | null
  tracing: boolean
  prompt_version: string
  mode: 'llm' | 'template'
}

// ---------------------------------------------------------------- detailed analysis (insights, movers)

export interface Insights extends SeriesLabel {
  freshness: Freshness
  history: { first_date: string; last_date: string; n_obs: number; all_time_low: number | null; all_time_low_date: string; all_time_high: number | null; all_time_high_date: string }
  position: { years: number; latest_date: string | null; latest: number | null; percentile: number | null; window_from: string | null; n_obs: number; low: number | null; low_date: string | null; high: number | null; high_date: string | null; median: number | null }
  same_month: { month: number | null; rank: number | null; n_years: number; vs_past_mean_pct: number | null; years: Array<{ year: number; mean: number | null; n_obs: number; to_date: boolean }> }
  year_month: Array<{ year: number; month: number; mean: number | null; n_obs: number; index: number | null }>
  volatility: {
    by_year: Array<{ year: number; volatility_pct: number | null; n_moves: number }>
    recent: { weeks: number; volatility_pct: number | null; n_moves: number; typical_pct: number | null; ratio: number | null }
  }
  isolated_spikes_excluded: number
  method: Record<string, string>
}

export interface MoverRow {
  commodity: string
  name_en: string
  name_ur: string
  category: string
  source: string
  latest: { date: string; price: number | null }
  change_pct: Record<'7d' | '30d' | '365d', number | null>
  week52: { low: number | null; high: number | null; n_obs: number; position: number | null }
  freshness: { status: FreshnessStatus; age_days: number | null }
}

export interface Movers {
  market: string
  price_type: 'wholesale' | 'retail'
  rows: MoverRow[]
  note: string
}

// ---------------------------------------------------------------- market report (farmers / investors)

export interface ReportCommodity {
  commodity: string
  name_en: string
  name_ur: string
  category: string
  source: string
  latest: { date: string; price: number | null }
  first_date: string
  n_obs: number
  freshness: FreshnessStatus
  seasonal: { months: Array<{ month: number; index: number | null }>; n_years: number; dearest_month: number | null; cheapest_month: number | null; swing_pct: number | null }
  growth_5y_pct: number | null
  growth_10y_pct: number | null
  volatility_3y_pct: number | null
  volatility_weeks: number
}

export interface MarketReport {
  market: string
  price_type: string
  latest_observation_date: string
  generated_for: string
  commodities: ReportCommodity[]
  correlation: { commodities: string[]; since: string; matrix: Array<Array<number | null>> }
  method: Record<string, string>
}

export interface SeriesReport extends SeriesLabel {
  freshness: Freshness
  storage: Array<{ month: number; hold: number; mean_pct: number | null; median_pct: number | null; share_up: number | null; n_years: number }>
  yearly: Array<{ year: number; mean: number | null; min: number | null; max: number | null; n_obs: number }>
  drawdown: { points: Array<{ week_end: string; price: number | null; peak: number | null; drawdown_pct: number | null }>; worst_pct: number | null; worst_week: string | null; current_pct: number | null }
  moves: { n: number; bins: Array<{ from: number | null; to: number | null; count: number }>; percentiles: Record<string, number | null>; share_up?: number | null; share_flat?: number | null }
  cities: { markets: string[]; summary: Array<{ market: string; mean: number | null; share_cheapest_pct: number | null; mean_gap_vs_cheapest_pct: number | null; weeks_compared: number }>; points: Array<{ week_end: string; [market: string]: number | string | null }> }
  min_max_spread: { points: Array<{ month: string; spread_pct: number | null }>; median_pct: number | null }
  method: Record<string, string>
}

export interface Decomposition extends SeriesLabel {
  freshness: Freshness
  ok: boolean
  note: string | null
  weeks: number
  bridged_weeks: number
  from: string | null
  to: string | null
  trend_strength: number | null
  seasonal_strength: number | null
  seasonal_range: number | null
  points: Array<{ week_end: string; price: number | null; trend: number | null; seasonal: number | null; remainder: number | null; bridged: boolean }>
  method: string
}
