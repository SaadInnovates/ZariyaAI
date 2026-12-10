import type { ForecastBlock, ForecastStatus } from '../api/types'
import { formatDate, formatDateTime, formatPrice } from '../lib/format'
import { unavailableText, warningText } from '../lib/forecastText'

/** Google-Weather-style strip: one tile per horizon, clearly labelled as a forecast. */
export function ForecastStrip({ block, status, reason, lastObs }: { block: ForecastBlock | null; status: ForecastStatus; reason: string; lastObs: string | null }) {
  if (!block) {
    return (
      <div className="rounded-card border border-dashed border-border bg-bg p-3 text-sm text-muted">
        <p className="font-medium text-text">Forecast not available</p>
        <p className="mt-0.5">{unavailableText(status, reason, lastObs)}</p>
      </div>
    )
  }
  return (
    <div>
      <ul className="grid grid-cols-3 gap-2" aria-label="Forecast of the weekly average price">
        {block.points.map((p) => (
          <li key={p.horizon} className="rounded-card border border-forecast/30 bg-forecast-soft p-2.5 text-center">
            <p className="text-xs font-medium text-forecast-text">In {p.horizon} week{p.horizon > 1 ? 's' : ''}</p>
            <p className="num mt-0.5 text-lg font-semibold text-forecast-text">{formatPrice(p.yhat)}</p>
            <p className="text-xs text-muted">week to {formatDate(p.target_week)}</p>
          </li>
        ))}
      </ul>
      <p className="mt-2 text-xs text-muted">
        Forecast (not an observed price) of the weekly average, made {formatDateTime(block.generated_at)} from prices up to {formatDate(block.based_on_last_observation_date)}
        {block.model?.name ? ` · model ${block.model.name} ${block.model.version}` : ''}.
      </p>
      {block.warnings.length > 0 && (
        <ul className="mt-2 space-y-1 text-xs text-delayed">
          {block.warnings.map((w) => <li key={w}>⚠ {warningText(w)}</li>)}
        </ul>
      )}
    </div>
  )
}
