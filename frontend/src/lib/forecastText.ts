// Plain-language texts for forecast warnings and missing forecasts.
import type { ForecastStatus } from '../api/types'
import { formatDate } from './format'

const WARNING_TEXT: Record<string, string> = {
  stale_forecast: 'Newer prices have arrived since this forecast was made; it will be refreshed on the next daily run.',
  last_run_failed: 'The latest forecast run failed for this series; this is the last good forecast.',
}

const HORIZON_TEXT: Record<string, string> = {
  out_of_season: 'falls outside the months AMIS usually publishes this commodity',
  not_better_than_naive: "was not more accurate than last week's price for this series in past weeks",
  too_few_checks: 'has too few past forecasts to check its accuracy for this series',
  not_evaluated: 'has not been checked for this series yet',
}

export function warningText(w: string): string {
  const m = /^last_weekly_price_(\d+)_weeks_old$/.exec(w)
  if (m) return `The last weekly price used was ${m[1]} week${m[1] === '1' ? '' : 's'} old when this forecast was made.`
  const h = /^h(\d+)_(.+)$/.exec(w)
  if (h && HORIZON_TEXT[h[2]]) return `No ${h[1]}-week forecast: it ${HORIZON_TEXT[h[2]]}.`
  return WARNING_TEXT[w] ?? w
}

/** The per-series accuracy check refused every horizon (ADR-0015): the model did no better than last week's price. */
export const isNaiveBetter = (reason: string) => /not better than last week|not more accurate than last week/i.test(reason)

export interface RecentMoves {
  weeks: number                       // weekly prices found in the window
  low: number; high: number           // lowest and highest weekly average
  first: { week_end: string; price: number }
  last: { week_end: string; price: number }
  changePct: number                   // first -> last
  spreadPct: number                   // (high - low) / low
}

/** What the observed weekly prices did over the last `span` weeks (only weeks with a price; gaps are not filled).
 *  Null with fewer than `min` prices: too little to describe honestly. */
export function recentMoves(actual: Array<{ week_end: string; price: number | null }>, span = 12, min = 6): RecentMoves | null {
  const pts = actual.filter((p): p is { week_end: string; price: number; n_obs: number } => p.price != null)
    .sort((a, b) => a.week_end.localeCompare(b.week_end))
  if (!pts.length) return null
  const lastT = Date.parse(pts[pts.length - 1].week_end)
  const win = pts.filter((p) => lastT - Date.parse(p.week_end) <= (span - 1) * 7 * 86_400_000)
  if (win.length < min) return null
  const prices = win.map((p) => p.price)
  const low = Math.min(...prices), high = Math.max(...prices)
  const first = win[0], last = win[win.length - 1]
  return {
    weeks: win.length, low, high,
    first: { week_end: first.week_end, price: first.price }, last: { week_end: last.week_end, price: last.price },
    changePct: first.price ? ((last.price - first.price) / first.price) * 100 : 0,
    spreadPct: low ? ((high - low) / low) * 100 : 0,
  }
}

/** Below this spread between the lowest and highest weekly average, "moved little" is a fair description. */
export const SMALL_SPREAD_PCT = 10

/** Why there is no forecast, in plain words (the API's reason is shown as well). */
export function unavailableText(status: ForecastStatus, reason: string, lastObs: string | null): string {
  if (status === 'no_forecast' && /no production model/i.test(reason))
    return 'No forecasting model has passed the evaluation gate yet, so Zariya is not showing forecasts.'
  if (status === 'no_forecast') return 'No forecast has been made for this series yet.'
  if (status === 'out_of_season')
    return `Out of season: ${reason.replace(/^out of season:\s*/i, '')}${lastObs ? ` (last AMIS price ${formatDate(lastObs)})` : ''}. A forecast is shown again once the season starts.`
  if (status === 'unavailable') return `Not forecast: ${reason}${lastObs ? ` (last AMIS price ${formatDate(lastObs)})` : ''}.`
  if (status === 'failed') return `The last forecast attempt failed (${reason}).`
  return reason
}
