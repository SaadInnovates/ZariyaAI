import { Link, useSearchParams } from 'react-router'
import { useDashboard } from '../api/hooks'
import type { DashboardItem } from '../api/types'
import { ForecastStrip } from '../components/forecast'
import { Card, Change, EmptyState, ErrorState, Loading, Segmented, SourceLine, UrduName } from '../components/ui'
import { formatDate, formatPrice } from '../lib/format'
import { SCOPE_CITIES } from '../lib/scope'

const CITY_LABEL: Record<string, string> = { lahore: 'Lahore', faisalabad: 'Faisalabad', multan: 'Multan' }

/** The defining screen (DESIGN-BRIEF): today's rate, its date + source + freshness, the change since last week and the
 *  1/2/4-week forecast strip — on one phone screen. Switching city clears the old numbers at once (skeleton). */
export function Dashboard() {
  const [params, setParams] = useSearchParams()
  const city = SCOPE_CITIES.includes(params.get('city') ?? '') ? params.get('city')! : 'lahore'
  const q = useDashboard(city)
  const items = q.data?.items ?? []
  const withData = items.filter((i) => i.latest)
  const selectedCode = params.get('commodity') ?? (withData.find((i) => i.commodity === 'tomato') ?? withData[0])?.commodity
  const selected = items.find((i) => i.commodity === selectedCode)

  const set = (patch: Record<string, string>) => {
    const next = new URLSearchParams(params)
    Object.entries(patch).forEach(([k, v]) => next.set(k, v))
    setParams(next, { replace: true })
  }

  return (
    <div className="space-y-4">
      <div className="flex flex-wrap items-center justify-between gap-3">
        <h1 className="text-2xl font-semibold">Today in the mandi</h1>
        <Segmented label="City" value={city} onChange={(c) => set({ city: c })}
          options={SCOPE_CITIES.map((c) => ({ value: c, label: CITY_LABEL[c] ?? c }))} />
      </div>

      {q.isLoading && <Card><Loading label="Loading prices" lines={5} /></Card>}
      {q.isError && <ErrorState error={q.error} onRetry={() => q.refetch()} />}

      {q.data && (
        <div className="fade-in grid gap-4 lg:grid-cols-[minmax(0,3fr)_minmax(0,2fr)]">
          {selected ? <Hero item={selected} cityName={q.data.city_name_en} /> : <EmptyState title="No prices for this city yet" />}
          <Card aria-labelledby="others-h">
            <h2 id="others-h" className="mb-2 text-base font-semibold">All commodities in {q.data.city_name_en}</h2>
            <ul className="divide-y divide-border">
              {items.map((i) => (
                <li key={i.commodity}>
                  <button type="button" onClick={() => set({ commodity: i.commodity })} aria-current={i.commodity === selectedCode}
                    className={`flex w-full items-center justify-between gap-3 rounded-md px-2 py-2 text-left transition-colors duration-150 hover:bg-bg ${i.commodity === selectedCode ? 'bg-primary-soft' : ''}`}>
                    <span className="min-w-0">
                      <span className="block font-medium">{i.name_en}</span>
                      <UrduName text={i.name_ur} className="text-sm text-muted" />
                    </span>
                    {i.latest ? (
                      <span className="shrink-0 text-right">
                        <span className="num block font-semibold">{formatPrice(i.latest.price)}</span>
                        <span className="block text-xs"><Change pct={i.change_7d?.pct_change} /></span>
                      </span>
                    ) : (
                      <span className="shrink-0 text-xs text-muted">No AMIS data</span>
                    )}
                  </button>
                </li>
              ))}
            </ul>
            <p className="mt-3 text-xs text-muted">
              Wholesale price per kg as published by AMIS Punjab. Change is against the price about a week earlier.
              {' '}<Link to="/data-health" className="text-primary underline-offset-2 hover:underline">How fresh is the data?</Link>
            </p>
          </Card>
        </div>
      )}
    </div>
  )
}

function Hero({ item, cityName }: { item: DashboardItem; cityName: string }) {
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
          <p className="mt-3 text-sm">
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
