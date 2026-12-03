// Plain-language texts for forecast warnings and missing forecasts.
import type { ForecastStatus } from '../api/types'
import { formatDate } from './format'

const WARNING_TEXT: Record<string, string> = {
  stale_forecast: 'Newer prices have arrived since this forecast was made; it will be refreshed on the next daily run.',
  last_run_failed: 'The latest forecast run failed for this series; this is the last good forecast.',
}

export function warningText(w: string): string {
  const m = /^last_weekly_price_(\d+)_weeks_old$/.exec(w)
  if (m) return `The last weekly price used was ${m[1]} week${m[1] === '1' ? '' : 's'} old when this forecast was made.`
  return WARNING_TEXT[w] ?? w
}

/** Why there is no forecast, in plain words (the API's reason is shown as well). */
export function unavailableText(status: ForecastStatus, reason: string, lastObs: string | null): string {
  if (status === 'no_forecast' && /no production model/i.test(reason))
    return 'No forecasting model has passed the evaluation gate yet, so Zariya is not showing forecasts.'
  if (status === 'no_forecast') return 'No forecast has been made for this series yet.'
  if (status === 'unavailable') return `Not forecast: ${reason}${lastObs ? ` (last AMIS price ${formatDate(lastObs)})` : ''}.`
  if (status === 'failed') return `The last forecast attempt failed (${reason}).`
  return reason
}
