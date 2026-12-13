import { Link, useSearchParams } from 'react-router'
import { useDashboard } from '../api/hooks'
import { PriceHero } from '../components/PriceHero'
import { Card, Change, EmptyState, ErrorState, FreshnessPill, Loading, PageHeader, Segmented, UrduName } from '../components/ui'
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
    <div>
      <PageHeader title="Today in the mandi" intro="Wholesale prices per kg as published by AMIS Punjab, each with the day it was observed.">
        <Segmented full label="City" value={city} onChange={(c) => set({ city: c })}
          options={SCOPE_CITIES.map((c) => ({ value: c, label: CITY_LABEL[c] ?? c }))} />
      </PageHeader>

      {q.isLoading && (
        <div className="grid gap-5 lg:grid-cols-[minmax(0,1.3fr)_minmax(0,1fr)]">
          <div className="rounded-hero border border-border bg-surface p-6"><Loading label="Loading prices" lines={6} /></div>
          <Card className="hidden lg:block"><Loading lines={8} /></Card>
        </div>
      )}
      {q.isError && <ErrorState error={q.error} onRetry={() => q.refetch()} />}

      {q.data && (
        <div className="fade-in grid items-start gap-5 lg:grid-cols-[minmax(0,1.3fr)_minmax(0,1fr)]">
          {selected ? <PriceHero item={selected} cityName={q.data.city_name_en} />
            : <EmptyState title="No prices for this city yet" action={<Link to="/data-health" className="btn btn-secondary btn-sm">Check data health</Link>} />}

          <Card aria-labelledby="others-h" className="!p-0">
            <div className="flex items-baseline justify-between gap-3 border-b border-border px-4 py-3.5 sm:px-5">
              <h2 id="others-h" className="section-title">All commodities in {q.data.city_name_en}</h2>
              <span className="text-xs text-muted">{withData.length} of {items.length} with prices</span>
            </div>
            <ul className="divide-y divide-border">
              {items.map((i) => {
                const on = i.commodity === selectedCode
                return (
                  <li key={i.commodity}>
                    <button type="button" onClick={() => set({ commodity: i.commodity })} aria-current={on}
                      className={`relative flex w-full items-center justify-between gap-3 px-4 py-3 text-left transition-colors duration-150 sm:px-5
                        ${on ? 'bg-primary-soft/70' : 'hover:bg-bg'}`}>
                      {on && <span aria-hidden className="absolute inset-y-2 left-0 w-[3px] rounded-r bg-primary" />}
                      <span className="flex min-w-0 items-baseline gap-2.5">
                        <span className={`truncate font-medium ${on ? 'text-primary' : ''}`}>{i.name_en}</span>
                        <UrduName text={i.name_ur} className="shrink-0 text-sm text-muted" />
                      </span>
                      {i.latest && i.freshness && i.freshness.status !== 'fresh' ? (
                        // an old price never reads as today's (CLAUDE.md rule 5): its date and status instead of a change
                        <span className="flex shrink-0 flex-col items-end gap-0.5 text-right">
                          <span className="num font-semibold text-muted">{formatPrice(i.latest.price)}</span>
                          <span className="text-xs text-muted">from {formatDate(i.latest.date)}</span>
                          <FreshnessPill compact status={i.freshness.status} />
                        </span>
                      ) : i.latest ? (
                        <span className="flex shrink-0 flex-col items-end text-right">
                          <span className="num font-semibold">{formatPrice(i.latest.price)}</span>
                          <span className="text-xs"><Change pct={i.change_7d?.pct_change} /></span>
                        </span>
                      ) : (
                        <span className="shrink-0 text-xs text-muted">No AMIS data</span>
                      )}
                    </button>
                  </li>
                )
              })}
            </ul>
            <p className="border-t border-border px-4 py-3 text-xs text-muted sm:px-5">
              Change is against the price about a week earlier. <Link to="/data-health" className="link">How fresh is the data?</Link>
            </p>
          </Card>
        </div>
      )}
    </div>
  )
}
