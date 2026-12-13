import type { ReactNode } from 'react'
import { Link } from 'react-router'
import type { DashboardItem } from '../api/types'
import { formatDate, unitWord } from '../lib/format'
import { ForecastStrip } from './forecast'
import { Change, PriceFigure, SourceLine, UrduName } from './ui'

/** The dashboard price card (DESIGN-BRIEF, Google Weather): today's rate as one big figure, its source, date and
 *  freshness right under it, the change since last week; then, in its own tinted zone with a dashed edge, the
 *  1/2/4-week forecast, so an estimate can never be read as an observed price. Also used on the Landing page. */
export function PriceHero({ item, cityName, withForecast = true, children }: { item: DashboardItem; cityName: string; withForecast?: boolean; children?: ReactNode }) {
  const fc = item.forecast
  const old = item.freshness && item.freshness.status !== 'fresh'
  return (
    <article aria-labelledby={`hero-${item.commodity}`} className="fade-in overflow-hidden rounded-hero border border-border bg-surface shadow-[var(--shadow-hero)]">
      <div className="px-5 pt-5 pb-6 sm:px-7 sm:pt-6">
        <div className="flex items-start justify-between gap-4">
          <div className="min-w-0">
            <h2 id={`hero-${item.commodity}`} className="display text-[1.6rem] font-semibold leading-tight">{item.name_en}</h2>
            <p className="mt-0.5 text-sm text-muted">Wholesale, {cityName} AMIS mandi</p>
          </div>
          <UrduName text={item.name_ur} className="-mt-1 shrink-0 text-[1.7rem] text-text" />
        </div>

        {item.latest ? (
          <>
            <p className="mt-5 text-hero-figure font-semibold leading-none lg:text-hero-figure-lg">
              <PriceFigure value={item.latest.price} old={!!old} /><span className="ml-2 align-baseline font-sans text-base font-medium tracking-normal text-muted">per {unitWord(item.unit)}</span>
            </p>
            <div className="mt-3">
              <SourceLine source="AMIS" date={item.latest.date} status={item.freshness?.status} ageDays={item.freshness?.age_days} />
            </div>
            {old && (
              <p className="mt-3 rounded-md border border-delayed/25 bg-delayed-soft px-3 py-2 text-sm text-delayed">
                This is the latest price AMIS has published — from {formatDate(item.latest.date)}, not today.
              </p>
            )}
            <p className="mt-3 text-[0.975rem]">
              <Change pct={item.change_7d?.pct_change} label={item.change_7d?.from_date ? `since ${formatDate(item.change_7d.from_date)}` : 'vs last week'} />
            </p>
          </>
        ) : (
          <div className="mt-5 rounded-md border border-dashed border-border-strong bg-bg px-4 py-5 text-center">
            <p className="font-medium">AMIS publishes no {item.name_en.toLowerCase()} price for {cityName}</p>
            <p className="mt-1 text-sm text-muted">Pick another commodity or city.</p>
          </div>
        )}
      </div>

      {children && <div className="border-t border-border px-5 pt-4 pb-5 sm:px-7">{children}</div>}

      {withForecast && <div className="border-t border-dashed border-forecast/40 bg-forecast-soft/60 px-5 pt-4 pb-5 sm:px-7">
        <div className="mb-3 flex items-baseline justify-between gap-3">
          <h3 className="text-sm font-semibold text-forecast-text">Next weeks (forecast)</h3>
          <Link to={`/forecasting?commodity=${item.commodity}&city=${item.market.replace(/_amis$/, '')}`} className="text-sm font-medium text-primary hover:text-primary-strong hover:underline">
            Forecast details
          </Link>
        </div>
        <ForecastStrip tone="tinted" block={fc?.forecast ?? null} status={fc?.status ?? 'no_forecast'} reason={fc?.reason ?? ''} lastObs={item.latest?.date ?? null}
          series={{ commodity: item.commodity, market: item.market }} unit={item.unit} />
      </div>}
    </article>
  )
}
