import { Link, useSearchParams } from 'react-router'
import { useDashboard } from '../api/hooks'
import { PriceHero } from '../components/PriceHero'
import type { DashboardItem } from '../api/types'
import { Card, Change, EmptyState, ErrorState, FreshnessPill, Loading, PageHeader, ScopeBar, Segmented, UnitMark, UrduName } from '../components/ui'
import { usePhone } from '../lib/useMedia'
import { formatDate, formatPrice } from '../lib/format'
import { SCOPE_CITIES } from '../lib/scope'

const CITY_LABEL: Record<string, string> = { lahore: 'Lahore', faisalabad: 'Faisalabad', multan: 'Multan' }

/** The defining screen (DESIGN-BRIEF): today's rate, its date + source + freshness, the change since last week and the
 *  1/2/4-week forecast strip — on one phone screen. Switching city clears the old numbers at once (skeleton). */
export function Dashboard() {
  const [params, setParams] = useSearchParams()
  const city = SCOPE_CITIES.includes(params.get('city') ?? '') ? params.get('city')! : 'lahore'
  const q = useDashboard(city)
  const phone = usePhone()
  const items = q.data?.items ?? []
  const withData = items.filter((i) => i.latest)
  const selectedCode = params.get('commodity') ?? (withData.find((i) => i.commodity === 'tomato') ?? withData[0])?.commodity
  const selected = items.find((i) => i.commodity === selectedCode)

  const set = (patch: Record<string, string>) => {
    const next = new URLSearchParams(params)
    Object.entries(patch).forEach(([k, v]) => next.set(k, v))
    setParams(next, { replace: true })
  }

  const recent = items.filter((i) => i.latest && i.freshness?.status !== 'stale' && i.freshness?.status !== 'source_unavailable')
  const notNow = items.filter((i) => !recent.includes(i))

  return (
    <div>
      <PageHeader title="Today in the mandi" intro="Wholesale prices as published by AMIS Punjab, per kg unless marked, each with the day it was observed." />
      <ScopeBar>
        <Segmented full label="City" value={city} onChange={(c) => set({ city: c })}
          options={SCOPE_CITIES.map((c) => ({ value: c, label: CITY_LABEL[c] ?? c }))} />
      </ScopeBar>

      {q.isLoading && (
        <div className="grid gap-5 lg:grid-cols-[minmax(0,1.3fr)_minmax(0,1fr)]">
          <div className="rounded-hero border border-border bg-surface p-6"><Loading label="Loading prices" lines={6} /></div>
          <Card className="hidden lg:block"><Loading lines={8} /></Card>
        </div>
      )}
      {q.isError && <ErrorState error={q.error} onRetry={() => q.refetch()} />}

      {q.data && (
        <div className="fade-in grid items-start gap-3 sm:gap-5 lg:grid-cols-[minmax(0,1.3fr)_minmax(0,1fr)]">
          {phone && items.length > 1 && (
            <CommodityChips items={recent.length ? [...recent, ...notNow] : items} selected={selectedCode} onPick={(c) => set({ commodity: c })} />
          )}
          {selected ? <PriceHero item={selected} cityName={q.data.city_name_en} />
            : <EmptyState title="No prices for this city yet" action={<Link to="/data-health" className="btn btn-secondary btn-sm">Check data health</Link>} />}

          <Card aria-labelledby="others-h" className="!p-0">
            <div className="flex items-baseline justify-between gap-3 border-b border-border px-4 py-3.5 sm:px-5">
              <h2 id="others-h" className="section-title">All commodities in {q.data.city_name_en}</h2>
              <span className="text-xs text-muted">{withData.length} of {items.length} with prices</span>
            </div>
            {recent.length > 0 && <ListGroup title="Published recently" items={recent} selected={selectedCode} onPick={(c) => set({ commodity: c })} />}
            {notNow.length > 0 && <ListGroup title="Not currently published" items={notNow} selected={selectedCode} onPick={(c) => set({ commodity: c })} muted />}
            <p className="border-t border-border px-4 py-3 text-xs text-muted sm:px-5">
              Change is against the price about a week earlier. <Link to="/data-health" className="link">How fresh is the data?</Link>
            </p>
          </Card>
        </div>
      )}
    </div>
  )
}

/** Phones: the same commodities as the list, as one scrolling row of chips above the price (one tap to switch). */
function CommodityChips({ items, selected, onPick }: { items: DashboardItem[]; selected?: string; onPick: (c: string) => void }) {
  return (
    <div role="group" aria-label="Commodity" className="-mx-4 flex gap-2 overflow-x-auto px-4 pb-1 [scrollbar-width:none]">
      {items.map((i) => {
        const on = i.commodity === selected
        return (
          <button key={i.commodity} type="button" aria-pressed={on} onClick={() => onPick(i.commodity)}
            className={`inline-flex min-h-11 shrink-0 items-center gap-1.5 rounded-full border px-3.5 text-sm font-medium transition-colors duration-[var(--motion-fast)]
              ${on ? 'border-primary-line bg-primary-soft text-primary' : `border-border-strong bg-surface ${i.latest ? 'text-text' : 'text-muted'}`}`}>
            {i.name_en}<UrduName text={i.name_ur} className="text-sm font-normal text-muted" />
          </button>
        )
      })}
    </div>
  )
}

/** One group of the commodity list. "Not currently published" is in muted ink, each price with its date and age. */
function ListGroup({ title, items, selected, onPick, muted = false }: { title: string; items: DashboardItem[]; selected?: string; onPick: (c: string) => void; muted?: boolean }) {
  return (
    <section aria-label={title}>
      <h3 className="border-b border-border bg-bg/60 px-4 py-1.5 text-label font-medium text-muted sm:px-5 lg:text-label-lg">{title}</h3>
      <ul className="divide-y divide-border">
        {items.map((i) => {
          const on = i.commodity === selected
          const old = i.latest && i.freshness && i.freshness.status !== 'fresh'
          return (
            <li key={i.commodity}>
              <button type="button" onClick={() => onPick(i.commodity)} aria-current={on}
                className={`relative flex w-full items-center justify-between gap-3 px-4 py-3 text-left transition-colors duration-150 sm:px-5
                  ${on ? 'bg-primary-soft/70' : 'hover:bg-bg'}`}>
                {on && <span aria-hidden className="absolute inset-y-2 left-0 w-[3px] rounded-r bg-primary" />}
                <span className="flex min-w-0 flex-wrap items-baseline gap-x-2.5">
                  <span className={`font-medium ${on ? 'text-primary' : muted ? 'text-muted' : ''}`}>{i.name_en}</span>
                  <UrduName text={i.name_ur} className="text-sm text-muted" />
                </span>
                {old ? (
                  // an old price never reads as today's (CLAUDE.md rule 5): its date, age and status instead of a change
                  <span className="flex shrink-0 flex-col items-end gap-0.5 text-right">
                    <span className="num font-semibold text-muted">{formatPrice(i.latest!.price)}<UnitMark unit={i.unit} /></span>
                    <span className="text-xs text-muted">from {formatDate(i.latest!.date)}</span>
                    <FreshnessPill compact status={i.freshness!.status} ageDays={i.freshness!.age_days} />
                  </span>
                ) : i.latest ? (
                  <span className="flex shrink-0 flex-col items-end text-right">
                    <span className="num font-semibold">{formatPrice(i.latest.price)}<UnitMark unit={i.unit} /></span>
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
    </section>
  )
}
