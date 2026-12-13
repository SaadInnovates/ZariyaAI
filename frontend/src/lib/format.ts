import type { DailyPoint, PeriodPoint } from '../api/types'

// Formatting for prices, dates and changes. Dates are shown as "2 Dec 2026" so a stale date is unmistakable.

const MONTHS = ['Jan', 'Feb', 'Mar', 'Apr', 'May', 'Jun', 'Jul', 'Aug', 'Sep', 'Oct', 'Nov', 'Dec']

/** "2026-12-02" -> "2 Dec 2026" (parsed as a calendar date: no timezone shift). */
export function formatDate(iso: string | null | undefined): string {
  if (!iso) return '—'
  const [y, m, d] = iso.slice(0, 10).split('-').map(Number)
  if (!y || !m || !d) return iso
  return `${d} ${MONTHS[m - 1]} ${y}`
}

/** "2026-12-02" -> "2 Dec" (chart axes). */
export function formatShortDate(iso: string): string {
  const [, m, d] = iso.slice(0, 10).split('-').map(Number)
  return d && m ? `${d} ${MONTHS[m - 1]}` : iso
}

/** ISO timestamp -> "2 Dec 2026, 15:04" in Pakistan time. */
export function formatDateTime(iso: string | null | undefined): string {
  if (!iso) return '—'
  const t = new Date(iso)
  if (Number.isNaN(t.getTime())) return iso
  return t.toLocaleString('en-GB', { timeZone: 'Asia/Karachi', day: 'numeric', month: 'short', year: 'numeric', hour: '2-digit', minute: '2-digit' })
}

/* The one place where numbers become text (redesign brief §3). Display rounding only: stored and API values are
   never changed. Missing values are an em dash; the reason is shown next to it by the caller. */

export const MISSING = '—'
/** Narrow no-break space between a number and "%" (a thin space that never wraps the sign away from its number). */
export const THIN = ' '
/** True minus (U+2212): lines up with "+" in tabular figures. */
export const MINUS = '−'
/** No-break space after "Rs", so the currency never ends a line on its own. */
const NB = '\u00A0'

const missing = (v: number | null | undefined): v is null | undefined => v === null || v === undefined || Number.isNaN(v)

const pkr = new Intl.NumberFormat('en-PK', { minimumFractionDigits: 2, maximumFractionDigits: 2 })
const pkrWhole = new Intl.NumberFormat('en-PK', { maximumFractionDigits: 0 })
const grouped = new Intl.NumberFormat('en-GB', { maximumFractionDigits: 0 })

/** Observed price, as published: 123.4 -> "Rs 123.40" (two decimals, so prices line up in tabular columns). */
export function formatPrice(v: number | null | undefined): string {
  return missing(v) ? MISSING : `Rs${NB}${pkr.format(v)}`
}

/** A forecast is an estimate: whole rupees only, never decimals. 81.68 -> "Rs 82". */
export function formatForecast(v: number | null | undefined): string {
  return missing(v) ? MISSING : `Rs${NB}${pkrWhole.format(Math.round(v))}`
}

/** The 80 % range of a forecast: "likely Rs 66–103". */
export function formatForecastRange(lower: number | null | undefined, upper: number | null | undefined): string {
  if (missing(lower) || missing(upper)) return MISSING
  return `likely Rs${NB}${pkrWhole.format(Math.round(lower))}–${pkrWhole.format(Math.round(upper))}`
}

/** A signed rupee difference: "+Rs 4.20", "−Rs 3.10", "Rs 0.00". */
export function formatPriceChange(v: number | null | undefined): string {
  if (missing(v)) return MISSING
  const r = Number(v.toFixed(2))
  return `${r > 0 ? '+' : r < 0 ? MINUS : ''}Rs${NB}${pkr.format(Math.abs(r))}`
}

/** The number of a price without "Rs", for PriceFigure (which sets "Rs" smaller): "70.00" observed, "82" forecast. */
export function priceDigits(v: number | null | undefined, kind: 'observed' | 'forecast' = 'observed'): string {
  if (missing(v)) return MISSING
  return kind === 'forecast' ? pkrWhole.format(Math.round(v)) : pkr.format(v)
}


/** Signed percentage with an arrow, so direction never depends on colour alone. Flat is "0.0 %" with no arrow. */
export function formatPct(v: number | null | undefined, digits = 1): { text: string; dir: 'up' | 'down' | 'flat' | 'none' } {
  if (missing(v)) return { text: MISSING, dir: 'none' }
  const r = Number(v.toFixed(digits))
  if (r === 0) return { text: `${(0).toFixed(digits)}${THIN}%`, dir: 'flat' }
  return { text: `${r > 0 ? '▲ +' : `▼ ${MINUS}`}${Math.abs(r).toFixed(digits)}${THIN}%`, dir: r > 0 ? 'up' : 'down' }
}

/** Signed percentage without an arrow (tables, tooltips): "+3.2 %", "−17.6 %", "0.0 %". */
export function formatSignedPct(v: number | null | undefined, digits = 1): string {
  if (missing(v)) return MISSING
  const r = Number(v.toFixed(digits))
  return `${r > 0 ? '+' : r < 0 ? MINUS : ''}${Math.abs(r).toFixed(digits)}${THIN}%`
}

/** An unsigned share or size: "12.3 %" (volatility, coverage, share of weeks). */
export function formatPercent(v: number | null | undefined, digits = 1): string {
  return missing(v) ? MISSING : `${v.toFixed(digits)}${THIN}%`
}

/** A count with thousands separators: 12345 -> "12,345". */
export function formatCount(v: number | null | undefined): string {
  return missing(v) ? MISSING : grouped.format(v)
}

/** A plain decimal (error ratios, correlations): 0.8312 -> "0.83". */
export function formatDecimal(v: number | null | undefined, digits = 2): string {
  return missing(v) ? MISSING : v.toFixed(digits)
}

/** Two calendar dates as one range: "16–23 Dec 2026", "28 Nov – 4 Dec 2026", "28 Dec 2026 – 3 Jan 2027". */
export function formatDateRange(from: string | null | undefined, to: string | null | undefined): string {
  if (!from || !to) return formatDate(from ?? to)
  const [y1, m1, d1] = from.slice(0, 10).split('-').map(Number)
  const [y2, m2, d2] = to.slice(0, 10).split('-').map(Number)
  if (!y1 || !y2) return `${formatDate(from)} – ${formatDate(to)}`
  if (y1 !== y2) return `${formatDate(from)} – ${formatDate(to)}`
  if (m1 !== m2) return `${d1} ${MONTHS[m1 - 1]} – ${d2} ${MONTHS[m2 - 1]} ${y2}`
  return d1 === d2 ? formatDate(to) : `${d1}–${d2} ${MONTHS[m2 - 1]} ${y2}`
}

/** How old an observation is, in words: "today", "1 day old", "45 days old", "7 months old", "4 years old".
 *  Show the exact date alongside (SourceLine does). */
export function formatAgeDays(days: number | null | undefined): string {
  if (missing(days)) return MISSING
  if (days <= 0) return 'today'
  if (days < 60) return days === 1 ? '1 day old' : `${days} days old`
  if (days < 730) { const m = Math.floor(days / 30.44); return `${m} months old` }
  const y = Math.floor(days / 365.25)
  return y === 1 ? '1 year old' : `${y} years old`
}

/** Days between an ISO date and today (Pakistan calendar dates; no timezone shift). */
export function daysSince(iso: string | null | undefined, today = new Date()): number | null {
  if (!iso) return null
  const [y, m, d] = iso.slice(0, 10).split('-').map(Number)
  if (!y || !m || !d) return null
  const t = Date.UTC(today.getFullYear(), today.getMonth(), today.getDate())
  return Math.round((t - Date.UTC(y, m - 1, d)) / 86_400_000)
}

/** ISO date `n` weeks before today (for chart windows). */
export function weeksAgo(n: number, today = new Date()): string {
  const t = new Date(today.getTime() - n * 7 * 86_400_000)
  return t.toISOString().slice(0, 10)
}

/** "2026-12-01" -> "Dec 2026" (monthly periods). */
export function formatMonth(iso: string | null | undefined): string {
  if (!iso) return '—'
  const [y, m] = iso.slice(0, 7).split('-').map(Number)
  return y && m ? `${MONTHS[m - 1]} ${y}` : iso
}

export function titleCase(code: string): string {
  return code.replace(/_/g, ' ').replace(/\b\w/g, (c) => c.toUpperCase())
}

/** The date of a history point, whatever its frequency (D: date, W: period_end, M: period_start). */
export const pointDate = (p: DailyPoint | PeriodPoint) => ('date' in p ? p.date : p.period_end ?? p.period_start ?? '')

/** Server notes in plain words: pandas frequency codes and library names are not for readers.
 *  "weekly (W-WED) mean" -> "weekly mean (weeks ending Wednesday)". */
export function plainNote(note: string | null | undefined): string {
  if (!note) return ''
  return note
    .replace(/weekly \(W-WED\) mean/g, 'weekly mean (weeks ending Wednesday)')
    .replace(/\(W-WED\)/g, '(weeks ending Wednesday)')
    .replace(/W-WED/g, 'weeks ending Wednesday')
    .replace(/empty periods have price null/g, 'empty periods stay empty')
    .replace(/statsmodels, /g, '')
    .replace(/\s*\(statsmodels\)/g, '')
}

/** The quantity a price is for, from a unit code: "pkr_per_kg" → "kg", "pkr_per_dozen" → "dozen". */
export function unitWord(unit: string | null | undefined): string {
  if (!unit) return 'kg'
  return unit.replace(/^pkr[_ ]per[_ ]/i, '').replace(/_/g, ' ')
}

/** A short unit mark for prices in a mixed list: nothing for the usual kg, "/dozen" for anything else. */
export function unitMark(unit: string | null | undefined): string {
  const w = unitWord(unit)
  return w === 'kg' ? '' : `/${w}`
}
