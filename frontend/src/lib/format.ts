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

const pkr = new Intl.NumberFormat('en-PK', { minimumFractionDigits: 2, maximumFractionDigits: 2 })

/** 123.4 -> "Rs 123.40": always two decimals, so prices line up in tabular columns. */
export function formatPrice(v: number | null | undefined): string {
  return v === null || v === undefined ? '—' : `Rs ${pkr.format(v)}`
}

export const UNIT_LABEL: Record<string, string> = { pkr_per_kg: 'per kg' }

/** Signed percentage with an arrow, so direction never depends on colour alone. */
export function formatPct(v: number | null | undefined, digits = 1): { text: string; dir: 'up' | 'down' | 'flat' | 'none' } {
  if (v === null || v === undefined || Number.isNaN(v)) return { text: '—', dir: 'none' }
  const r = Number(v.toFixed(digits))
  if (r === 0) return { text: `0${digits ? '.' + '0'.repeat(digits) : ''} %`, dir: 'flat' }
  // a true minus sign (U+2212) lines up with "+" in tabular figures
  return { text: `${r > 0 ? '▲ +' : '▼ −'}${Math.abs(r).toFixed(digits)} %`, dir: r > 0 ? 'up' : 'down' }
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
