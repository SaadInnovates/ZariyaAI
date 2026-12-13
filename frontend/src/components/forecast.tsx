import type { ForecastBlock, ForecastStatus } from '../api/types'
import { modelLabel } from '../lib/brand'
import { formatDate, formatDateTime, formatForecast, formatForecastRange } from '../lib/format'
import { unavailableText, warningText } from '../lib/forecastText'

const HORIZONS = [1, 2, 4]
/** Longer horizons (added 2026-12-13): shown apart, as a rough guide - their ranges are much wider. */
const FAR = [8, 12]

/** "Likely" = the 80 % range; say how often it held in past tests when that was measured. */
function rangeNote(block: ForecastBlock): string {
  const cov = block.model?.interval_coverage?.by_horizon
  const shares = cov ? Object.values(cov).map((v) => Math.round(v * 100)) : []
  const held = shares.length ? (Math.min(...shares) === Math.max(...shares) ? `${shares[0]} %` : `${Math.min(...shares)}–${Math.max(...shares)} %`) : null
  return `"Likely" is the 80 % range (Rs/kg): the weekly average should fall inside it about 8 times in 10${held ? `; in past tests it did ${held} of the time` : ''}.`
}

/** Google-Weather-style strip: one column per horizon, in the forecast colour and clearly labelled as a forecast.
 *  Columns are split by dashed rules (dashed = forecast everywhere in Zariya). */
export function ForecastStrip({ block, status, reason, lastObs, tone = 'surface' }: {
  block: ForecastBlock | null; status: ForecastStatus; reason: string; lastObs: string | null; tone?: 'surface' | 'tinted'
}) {
  if (!block) {
    return (
      <div className={`rounded-md border border-dashed border-border-strong p-3.5 text-sm text-muted ${tone === 'tinted' ? 'bg-surface/70' : 'bg-bg'}`}>
        <p className="font-medium text-text">Forecast not available</p>
        <p className="mt-0.5">{unavailableText(status, reason, lastObs)}</p>
      </div>
    )
  }
  return (
    <div>
      <HorizonRow block={block} horizons={HORIZONS} label="Forecast of the weekly average price" />
      <p className="mt-3 mb-1.5 text-xs font-medium text-muted">Further ahead · a rough guide, with much wider ranges</p>
      <HorizonRow block={block} horizons={FAR} label="Forecast further ahead" compact />
      <p className="mt-2.5 text-xs text-muted">
        Forecast (not an observed price) of the weekly average, made {formatDateTime(block.generated_at)} from prices up to {formatDate(block.based_on_last_observation_date)}
        {block.model ? `, by the ${modelLabel(block.model)}` : ''}.
        {block.points.some((p) => p.lower != null) && <> {rangeNote(block)}</>}
      </p>
      {block.warnings.length > 0 && (
        <ul className="mt-2 space-y-1 text-xs text-delayed">
          {block.warnings.map((w) => <li key={w} className="flex gap-1.5"><span aria-hidden>⚠</span>{warningText(w)}</li>)}
        </ul>
      )}
    </div>
  )
}

function HorizonRow({ block, horizons, label, compact = false }: { block: ForecastBlock; horizons: number[]; label: string; compact?: boolean }) {
  return (
      <ul className={`grid ${horizons.length === 3 ? 'grid-cols-3' : 'grid-cols-2'} divide-x divide-dashed divide-forecast/45 rounded-md border border-dashed border-forecast/45 bg-surface/80`} aria-label={label}>
        {horizons.map((h) => {
          const p = block.points.find((x) => x.horizon === h)
          return p ? (
            <li key={h} className="px-2 py-3 text-center sm:px-3">
              <p className="text-xs font-medium text-forecast-text">In {h} week{h > 1 ? 's' : ''}</p>
              <p className={`figure mt-1 font-semibold leading-tight text-forecast-text ${compact ? 'text-lg' : 'text-[1.35rem] sm:text-2xl'}`}>{formatForecast(p.yhat)}</p>
              {p.lower != null && p.upper != null && (
                <p className="num mt-0.5 text-[0.8125rem] text-forecast-text" title="80 % range: the weekly average is likely to fall between these two prices">
                  {formatForecastRange(p.lower, p.upper)}
                </p>
              )}
              <p className="mt-0.5 text-[0.75rem] text-muted">week to {formatDate(p.target_week)}</p>
            </li>
          ) : (
            <li key={h} className="px-2 py-3 text-center sm:px-3">
              <p className="text-xs font-medium text-muted">In {h} week{h > 1 ? 's' : ''}</p>
              <p className="figure mt-1 text-[1.35rem] font-semibold leading-tight text-muted sm:text-2xl" aria-label="not forecast">—</p>
              <p className="mt-0.5 text-[0.75rem] text-muted">not forecast</p>
            </li>
          )
        })}
      </ul>
  )
}
