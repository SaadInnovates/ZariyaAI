// Data for the landing page's "price field": each furrow is one real AMIS weekly series (two years), its height the
// price relative to that series' own average, with the served 1/2/4-week forecast as a dashed tip. Nothing here is
// invented: with no data the field stays flat and the caption says why.
import { useCommodities, useCompare, useForecastOverview } from '../../api/hooks'
import type { ForecastOverview } from '../../api/types'
import { weeksAgo } from '../../lib/format'
import { cityOf, FEATURED_COMMODITIES, SCOPE_CITIES } from '../../lib/scope'

export const FIELD_WEEKS = 104
export const MAX_ROWS = 6

export interface FieldForecast { horizon: number; week: string; yhat: number; height: number }
export interface FieldRow {
  id: string
  commodity: string
  name: string
  nameUr?: string
  dates: string[]
  values: Array<number | null>
  heights: Array<number | null>
  forecast: FieldForecast[]
  latest: { date: string; price: number | null }
  unit: string
}
export interface FieldData { city: string; market: string; from: string; to: string; rows: FieldRow[] }

/** Ridge height from a price: the log of price over the series' own mean, so a Rs 40 and a Rs 270 series share
 *  one scale ("double its average" looks the same for both). Clamped so one spike cannot dwarf the field. */
export function heightOf(price: number, mean: number): number {
  return Math.min(1.9, Math.max(0.08, 0.62 + 0.95 * Math.log(price / mean)))
}

/** The market with the most series that are current (last price within 45 days of the newest one), and those series. */
export function pickSeries(overview: ForecastOverview | undefined): { market: string; commodities: string[] } | null {
  if (!overview?.series.length) return null
  const newest = overview.series.map((s) => s.last_observation_date ?? '').sort().at(-1) ?? ''
  if (!newest) return null
  const cutoff = new Date(new Date(newest).getTime() - 45 * 86_400_000).toISOString().slice(0, 10)
  const byMarket = new Map<string, string[]>()
  for (const s of overview.series) {
    if (!s.last_observation_date || s.last_observation_date < cutoff) continue
    byMarket.set(s.market, [...(byMarket.get(s.market) ?? []), s.commodity])
  }
  const ranked = [...byMarket.entries()]
    .sort((a, b) => b[1].length - a[1].length || SCOPE_CITIES.indexOf(cityOf(a[0])) - SCOPE_CITIES.indexOf(cityOf(b[0])))
  const top = ranked[0]
  if (!top || top[1].length < 2) return null
  const order = (c: string) => (FEATURED_COMMODITIES.includes(c) ? FEATURED_COMMODITIES.indexOf(c) : 99)
  return { market: top[0], commodities: [...top[1]].sort((a, b) => order(a) - order(b)).slice(0, MAX_ROWS) }
}

export function useFieldData(): { data: FieldData | null; status: 'loading' | 'ready' | 'empty' } {
  const overview = useForecastOverview()
  const commodities = useCommodities()
  const pick = pickSeries(overview.data)
  const from = weeksAgo(FIELD_WEEKS)
  const compare = useCompare(
    { market: pick?.market, commodities: pick?.commodities.join(','), freq: 'W', from },
    Boolean(pick),
  )

  if (overview.isError || compare.isError || (overview.data && !pick)) return { data: null, status: 'empty' }
  if (!compare.data || !pick) return { data: null, status: 'loading' }

  const points = compare.data.points
  const dates = points.map((p) => String(p.period_end ?? p.period_start ?? ''))
  const rows: FieldRow[] = compare.data.series.map((s) => {
    const values = points.map((p) => (typeof p[s.id] === 'number' ? (p[s.id] as number) : null))
    const seen = values.filter((v): v is number => v !== null && v > 0)
    const mean = seen.reduce((a, b) => a + b, 0) / Math.max(1, seen.length)
    const fc = overview.data?.series.find((x) => x.commodity === s.commodity && x.market === s.market)?.forecast
    const c = commodities.data?.find((x) => x.code === s.commodity)
    return {
      id: s.id, commodity: s.commodity, name: c?.name_en ?? s.commodity, nameUr: c?.name_ur,
      dates, values,
      heights: values.map((v) => (v && mean ? heightOf(v, mean) : null)),
      forecast: (fc?.points ?? []).map((p) => ({ horizon: p.horizon, week: p.target_week, yhat: p.yhat, height: heightOf(p.yhat, mean) })),
      latest: s.latest, unit: s.unit,
    }
  })
  return { data: { city: cityOf(pick.market), market: pick.market, from: dates[0] ?? from, to: dates.at(-1) ?? '', rows }, status: rows.length ? 'ready' : 'empty' }
}
