import { Link } from 'react-router'
import type { DashboardItem } from '../api/types'
import { formatDate, formatPrice } from '../lib/format'
import { ForecastStrip } from './forecast'
import { Card, Change, EmptyState, SourceLine, UrduName } from './ui'

/** The dashboard price card (DESIGN-BRIEF, Google Weather): today's rate as one big number, its source, date and
 *  freshness right under it, the change since last week, then the 1/2/4-week forecast strip. Also used on the Landing page. */
export function PriceHero({ item, cityName }: { item: DashboardItem; cityName: string }) {
  const fc = item.forecast
  return (
    <Card aria-labelledby="hero-h" className="fade-in" as="article">
      <div className="flex items-start justify-between gap-3">
        <div>
          <h2 id="hero-h" className="text-xl font-semibold">{item.name_en}</h2>
          <p className="text-sm text-muted">Wholesale · {cityName} AMIS mandi</p>
        </div>
        <UrduName text={item.name_ur} className="text-2xl" />
      </div>

      {item.latest ? (
        <>
          <p className="num mt-4 text-5xl font-bold tracking-tight">
            {formatPrice(item.latest.price)}<span className="ml-2 text-base font-medium text-muted">per kg</span>
          </p>
          <div className="mt-2">
            <SourceLine source="AMIS" date={item.latest.date} status={item.freshness?.status} ageDays={item.freshness?.age_days} />
          </div>
          {item.freshness && item.freshness.status !== 'fresh' && (
            <p className="mt-2 rounded-md bg-delayed-soft px-3 py-2 text-sm text-delayed">
              This is the latest price AMIS has published — from {formatDate(item.latest.date)}, not today.
            </p>
          )}
          <p className="mt-3 text-base">
            <Change pct={item.change_7d?.pct_change} label={item.change_7d?.from_date ? `since ${formatDate(item.change_7d.from_date)}` : 'vs last week'} />
          </p>
        </>
      ) : (
        <div className="mt-4"><EmptyState title={`AMIS publishes no ${item.name_en.toLowerCase()} price for ${cityName}`}>Pick another commodity or city.</EmptyState></div>
      )}

      <div className="mt-5 border-t border-border pt-4">
        <h3 className="mb-2 text-sm font-semibold">Next weeks (forecast)</h3>
        <ForecastStrip block={fc?.forecast ?? null} status={fc?.status ?? 'no_forecast'} reason={fc?.reason ?? ''} lastObs={item.latest?.date ?? null} />
        <Link to={`/forecasting?commodity=${item.commodity}&city=${item.market.replace(/_amis$/, '')}`} className="mt-3 inline-block text-sm font-medium text-primary hover:text-primary-strong">
          Forecast details →
        </Link>
      </div>
    </Card>
  )
}
