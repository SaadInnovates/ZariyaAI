import { useForecast } from '../api/hooks'
import type { ForecastBlock, ForecastPoint, ForecastStatus } from '../api/types'
import { modelLabel } from '../lib/brand'
import { formatDate, formatDateTime, formatForecastRange, formatPercent, formatPrice, formatSignedPct, MISSING, unitWord } from '../lib/format'
import { Disclosure, PriceFigure } from './ui'
import { isNaiveBetter, recentMoves, SMALL_SPREAD_PCT, unavailableText, warningText } from '../lib/forecastText'

const HORIZONS = [1, 2, 4]
/** Longer horizons (added 2026-12-13): shown apart, as a rough guide - their ranges are much wider. */
const FAR = [8, 12]

/** "Likely" = the 80 % range; say how often it held in past tests when that was measured. */
function rangeNote(block: ForecastBlock): string {
  const cov = block.model?.interval_coverage?.by_horizon
  const shares = cov ? Object.values(cov).map((v) => Math.round(v * 100)) : []
  const held = shares.length ? (Math.min(...shares) === Math.max(...shares) ? `${shares[0]} %` : `${Math.min(...shares)}–${Math.max(...shares)} %`) : null
  return `"Likely" is the 80 % range: the weekly average should fall inside it about 8 times in 10${held ? `; in past tests it did ${held} of the time` : ''}.`
}

/** The forecast zone: one column per horizon in the forecast colour, split by dashed rules (dashed = forecast everywhere
 *  in Zariya). Under it one visible provenance line; what "likely" means sits in a Disclosure. */
export function ForecastStrip({ block, status, reason, lastObs, tone = 'surface', series, unit }: {
  block: ForecastBlock | null; status: ForecastStatus; reason: string; lastObs: string | null; tone?: 'surface' | 'tinted'
  /** the series, so a refused forecast can say what the observed prices did instead */
  series?: { commodity: string; market: string }; unit?: string
}) {
  if (!block) {
    const naive = status === 'unavailable' && isNaiveBetter(reason)
    return (
      <div className={`rounded-md border border-dashed border-border-strong p-3.5 text-sm text-muted ${tone === 'tinted' ? 'bg-surface/70' : 'bg-bg'}`}>
        <p className="font-medium text-text">Forecast not available</p>
        {naive && series
          ? <NaiveBetterNote series={series} unit={unit} lastObs={lastObs} />
          : <p className="mt-0.5">{unavailableText(status, reason, lastObs)}</p>}
      </div>
    )
  }
  const hasRange = block.points.some((p) => p.lower != null)
  return (
    <div>
      <HorizonRow block={block} horizons={HORIZONS} label="Forecast of the weekly average price" />
      <p className="mt-3 mb-1.5 text-label font-medium text-muted lg:text-label-lg">Further ahead · a rough guide, with much wider ranges</p>
      <HorizonRow block={block} horizons={FAR} label="Forecast further ahead" compact />
      <p className="mt-2.5 text-footnote text-muted lg:text-footnote-lg">
        Forecast of the weekly average, not an observed price. Made {formatDateTime(block.generated_at)} from prices up to {formatDate(block.based_on_last_observation_date)}
        {block.model ? `, by the ${modelLabel(block.model)}` : ''}.
      </p>
      {hasRange && (
        <Disclosure summary={<>What &ldquo;likely&rdquo; means</>} className="mt-1.5 text-footnote lg:text-footnote-lg">
          <p className="text-muted">{rangeNote(block)}</p>
        </Disclosure>
      )}
      {block.warnings.length > 0 && (
        <ul className="mt-2 space-y-1 text-footnote text-delayed lg:text-footnote-lg">
          {block.warnings.map((w) => <li key={w} className="flex gap-1.5"><span aria-hidden>⚠</span>{warningText(w)}</li>)}
        </ul>
      )}
    </div>
  )
}

function HorizonRow({ block, horizons, label, compact = false }: { block: ForecastBlock; horizons: number[]; label: string; compact?: boolean }) {
  return (
    <ul className={`grid ${horizons.length === 3 ? 'grid-cols-3' : 'grid-cols-2'} divide-x divide-dashed divide-forecast/45 rounded-md border border-dashed border-forecast/45 bg-surface/80`} aria-label={label}>
      {horizons.map((h) => <ForecastCell key={h} horizon={h} point={block.points.find((x) => x.horizon === h)} compact={compact} />)}
    </ul>
  )
}

/** One horizon: "In 2 weeks", the forecast in whole rupees, its likely range and the week it is for.
 *  A horizon that is not forecast shows an em dash with "not forecast" (the reason is in the warnings below). */
export function ForecastCell({ horizon, point, compact = false, title }: {
  horizon: number; point?: Pick<ForecastPoint, 'yhat' | 'lower' | 'upper' | 'target_week'>; compact?: boolean; title?: string
}) {
  const when = title ?? `In ${horizon} week${horizon > 1 ? 's' : ''}`
  const size = compact ? 'text-lg' : 'text-figure-m lg:text-figure-m-lg'
  if (!point) {
    return (
      <li className="px-2 py-3 text-center sm:px-3">
        <p className="text-label font-medium text-muted lg:text-label-lg">{when}</p>
        <p className={`figure mt-1 font-semibold leading-tight text-muted ${size}`} aria-label="not forecast">{MISSING}</p>
        <p className="mt-0.5 text-footnote text-muted lg:text-footnote-lg">not forecast</p>
      </li>
    )
  }
  return (
    <li className="px-2 py-3 text-center sm:px-3">
      <p className="text-label font-medium text-forecast-text lg:text-label-lg">{when}</p>
      <p className={`mt-1 font-semibold leading-tight ${size}`}><PriceFigure value={point.yhat} kind="forecast" /></p>
      {point.lower != null && point.upper != null && (
        <p className="num mt-0.5 text-[0.8125rem] text-forecast-text">
          {/* the line may break after "likely", never inside the range */}
          likely <span className="whitespace-nowrap">{formatForecastRange(point.lower, point.upper).replace(/^likely /, '')}</span>
        </p>
      )}
      <p className="mt-0.5 text-footnote text-muted lg:text-footnote-lg">week to {formatDate(point.target_week)}</p>
    </li>
  )
}

/** A series whose forecasts were refused because the model did no better than last week's price (ADR-0015): say so,
 *  then describe what the observed weekly prices did over the last 12 weeks. Every number is an observed weekly
 *  average from the same series; nothing is forecast here. */
function NaiveBetterNote({ series, unit, lastObs }: { series: { commodity: string; market: string }; unit?: string; lastObs: string | null }) {
  const q = useForecast(series)            // the same request the Forecasting page makes (cached); 26 weeks of prices
  const m = q.data ? recentMoves(q.data.actual) : null
  const per = unitWord(unit ?? q.data?.unit ?? 'pkr_per_kg')
  return (
    <div className="mt-0.5 space-y-1.5">
      <p>
        In past weeks the model was not more accurate for this series than simply repeating last week&rsquo;s price,
        so Zariya shows no forecast here: last week&rsquo;s price is the better guide.
      </p>
      {m && m.low === m.high ? (
        <p>
          This price did not change: the weekly average was <span className="num font-medium text-text">{formatPrice(m.last.price)}</span> per {per} in
          each of the last {m.weeks} weeks with a price, up to the week to {formatDate(m.last.week_end)}.
        </p>
      ) : m ? (
        <p>
          {m.spreadPct <= SMALL_SPREAD_PCT ? 'This price moved little. ' : ''}
          Over the last {m.weeks} weeks with a price, the weekly average stayed between <span className="num font-medium text-text">{formatPrice(m.low)}</span> and{' '}
          <span className="num font-medium text-text">{formatPrice(m.high)}</span> per {per} ({formatPercent(m.spreadPct)} apart) and changed{' '}
          <span className="num font-medium text-text">{formatSignedPct(m.changePct)}</span> overall. Latest weekly average:{' '}
          <span className="num font-medium text-text">{formatPrice(m.last.price)}</span> per {per}, week to {formatDate(m.last.week_end)}.
        </p>
      ) : q.isLoading ? (
        <p>Loading the recent weekly prices…</p>
      ) : (
        lastObs && <p>Last AMIS price {formatDate(lastObs)}.</p>
      )}
    </div>
  )
}
