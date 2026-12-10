import { Link, useSearchParams } from 'react-router'
import { useDashboard } from '../api/hooks'
import { PriceHero } from '../components/PriceHero'
import { Card, Change, EmptyState, ErrorState, FreshnessPill, Loading, Segmented, UrduName } from '../components/ui'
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
        <Segmented full label="City" value={city} onChange={(c) => set({ city: c })}
          options={SCOPE_CITIES.map((c) => ({ value: c, label: CITY_LABEL[c] ?? c }))} />
      </div>

      {q.isLoading && <Card><Loading label="Loading prices" lines={5} /></Card>}
      {q.isError && <ErrorState error={q.error} onRetry={() => q.refetch()} />}

      {q.data && (
        <div className="fade-in grid gap-4 lg:grid-cols-[minmax(0,3fr)_minmax(0,2fr)]">
          {selected ? <PriceHero item={selected} cityName={q.data.city_name_en} /> : <EmptyState title="No prices for this city yet" />}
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
                    {i.latest && i.freshness && i.freshness.status !== 'fresh' ? (
                      // an old price never reads as today's (CLAUDE.md rule 5): its date and status instead of a change
                      <span className="shrink-0 text-right">
                        <span className="num block font-semibold text-muted">{formatPrice(i.latest.price)}</span>
                        <span className="block text-xs text-muted">from {formatDate(i.latest.date)}</span>
                        <FreshnessPill status={i.freshness.status} />
                      </span>
                    ) : i.latest ? (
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
