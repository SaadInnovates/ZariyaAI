import { useMemo, useState } from 'react'
import { Link, useSearchParams } from 'react-router'
import { useCities, useCommodities, useMovers } from '../api/hooks'
import type { MoverRow } from '../api/types'
import { Card, Change, EmptyState, ErrorState, FreshnessPill, Loading, PageHeader, RangeDot, ScopeBar, Segmented, Table, UnitMark, UrduName } from '../components/ui'
import { formatDate, formatPrice, titleCase } from '../lib/format'
import { marketOf, SCOPE_CITIES } from '../lib/scope'

type Window = '7d' | '30d' | '365d'
const WINDOW_LABEL: Record<Window, string> = { '7d': 'Past week', '30d': 'Past month', '365d': 'Past year' }
const SHORT: Record<Window, string> = { '7d': 'week', '30d': 'month', '365d': 'year' }

/** Rows whose latest price is recent enough to call a "move"; stale series stay in the table but not in the lists. */
const current = (r: MoverRow) => r.freshness.status === 'fresh' || r.freshness.status === 'delayed'

const HEAD = ['Commodity', 'Latest', 'Week', 'Month', 'Year', 'Past-year range', 'Data']
const ALIGN: Array<'left' | 'right'> = ['left', 'right', 'right', 'right', 'right', 'left', 'left']

/** One table row; a fresh row gets the quiet compact pill, a delayed or stale one the full pill. */
function moverRow(city: string, unitOf: (code: string) => string | undefined) {
  return (r: MoverRow) => [
    <Link to={`/analytics?commodity=${r.commodity}&city=${city}`} className="font-medium text-primary hover:underline">
      {r.name_en} <UrduName text={r.name_ur} className="ml-1 font-normal text-muted" />
    </Link>,
    <span>{formatPrice(r.latest.price)}<UnitMark unit={unitOf(r.commodity)} /><span className="block text-xs font-normal text-muted">{formatDate(r.latest.date)}</span></span>,
    <Change pct={r.change_pct['7d']} />, <Change pct={r.change_pct['30d']} />, <Change pct={r.change_pct['365d']} />,
    <RangeDot low={r.week52.low} high={r.week52.high} position={r.week52.position} />,
    <FreshnessPill compact={r.freshness.status === 'fresh'} status={r.freshness.status} ageDays={r.freshness.age_days} />,
  ]
}

/** Every commodity in one city's AMIS mandi: what rose, what fell, and where each price sits in its 52-week range. */
export function Movers() {
  const [params, setParams] = useSearchParams()
  const city = SCOPE_CITIES.includes(params.get('city') ?? '') ? params.get('city')! : 'lahore'
  const [win, setWin] = useState<Window>('7d')
  const [category, setCategory] = useState('all')
  const cities = useCities()
  const q = useMovers(marketOf(city))

  const rows = useMemo(() => q.data?.rows ?? [], [q.data])
  // the unit each commodity is sold in, from the catalog (movers rows do not carry it)
  const commodities = useCommodities()
  const unitOf = (code: string) => commodities.data?.find((c) => c.code === code)?.default_unit
  const categories = useMemo(() => [...new Set(rows.map((r) => r.category))].sort(), [rows])
  const shown = rows.filter((r) => category === 'all' || r.category === category)
  const ranked = shown.filter((r) => current(r) && r.change_pct[win] != null)
    .sort((a, b) => (b.change_pct[win] ?? 0) - (a.change_pct[win] ?? 0))
  const risers = ranked.filter((r) => (r.change_pct[win] ?? 0) > 0).slice(0, 5)
  const fallers = ranked.filter((r) => (r.change_pct[win] ?? 0) < 0).reverse().slice(0, 5)
  const table = [...shown].sort((a, b) => Number(current(b)) - Number(current(a))
    || Math.abs(b.change_pct[win] ?? -1) - Math.abs(a.change_pct[win] ?? -1))

  const row = moverRow(city, unitOf)
  const cityList = (cities.data ?? []).filter((c) => SCOPE_CITIES.includes(c.code))
    .sort((a, b) => SCOPE_CITIES.indexOf(a.code) - SCOPE_CITIES.indexOf(b.code))

  return (
    <div>
      <PageHeader title="Market movers" intro="Every commodity in one mandi: what got dearer, what got cheaper, and where today's price sits between its lowest and highest of the past year." />

      <ScopeBar>
        <Segmented full label="City" value={city} onChange={(c) => setParams({ city: c }, { replace: true })}
          options={(cityList.length ? cityList : SCOPE_CITIES.map((c) => ({ code: c, name_en: titleCase(c) }))).map((c) => ({ value: c.code, label: c.name_en }))} />
        <Segmented size="sm" label="Change over" value={win} onChange={setWin}
          options={(Object.keys(WINDOW_LABEL) as Window[]).map((w) => ({ value: w, label: WINDOW_LABEL[w] }))} />
        {categories.length > 1 && (
          <Segmented size="sm" label="Category" value={category} onChange={setCategory}
            options={[{ value: 'all', label: 'All' }, ...categories.map((c) => ({ value: c, label: titleCase(c) }))]} />
        )}
      </ScopeBar>

      {q.isLoading && <Card><Loading label="Loading prices" lines={8} /></Card>}
      {q.isError && <ErrorState error={q.error} onRetry={() => q.refetch()} />}
      {q.data && (rows.length === 0 ? <EmptyState title="No prices for this mandi in the past year" /> : (
        <>
          <div className="mb-5 grid grid-cols-1 gap-5 md:grid-cols-2">
            <MoverList unitOf={unitOf} id="risers-h" title={`Biggest rises, ${WINDOW_LABEL[win].toLowerCase()}`} rows={risers} win={win} city={city}
              empty={`Nothing got dearer over the past ${SHORT[win]}.`} />
            <MoverList unitOf={unitOf} id="fallers-h" title={`Biggest falls, ${WINDOW_LABEL[win].toLowerCase()}`} rows={fallers} win={win} city={city}
              empty={`Nothing got cheaper over the past ${SHORT[win]}.`} />
          </div>

          <Card aria-labelledby="all-movers-h">
            <h2 id="all-movers-h" className="section-title mb-3">All commodities <span className="font-normal text-muted">({shown.length})</span></h2>
            <div className="overflow-x-auto">
              <Table stack caption="Price changes of every commodity" className="min-w-[44rem]"
                head={HEAD} align={ALIGN} rows={table.filter(current).map(row)} />
            </div>
            {table.some((r) => !current(r)) && (
              <>
                <h3 className="mt-6 mb-1 text-sm font-semibold text-muted">Not currently published</h3>
                <p className="mb-2 text-xs text-muted">AMIS has no recent price for these; their changes are not counted as rises or falls.</p>
                <div className="overflow-x-auto">
                  <Table stack caption="Commodities without a recent price" className="min-w-[44rem]" head={HEAD} align={ALIGN} rows={table.filter((r) => !current(r)).map(row)} />
                </div>
              </>
            )}
            <p className="mt-3 border-t border-border pt-3 text-xs text-muted">
              AMIS Punjab · wholesale, per kg unless marked. Change compares the latest observed price with the one nearest to 7, 30 or 365 days
              before it; "—" means no price that far back. Likely data-entry spikes are left out. Commodities without a recent
              price are listed apart and never counted as rises or falls.
            </p>
          </Card>
        </>
      ))}
    </div>
  )
}

function MoverList({ id, title, rows, win, city, empty, unitOf }: { id: string; title: string; rows: MoverRow[]; win: Window; city: string; empty: string; unitOf: (code: string) => string | undefined }) {
  return (
    <Card aria-labelledby={id}>
      <h2 id={id} className="section-title mb-2">{title}</h2>
      {rows.length === 0 ? <p className="py-3 text-sm text-muted">{empty}</p> : (
        <ol className="divide-y divide-border">
          {rows.map((r) => (
            <li key={r.commodity} className="flex items-center justify-between gap-3 py-2.5 text-sm">
              <Link to={`/analytics?commodity=${r.commodity}&city=${city}`} className="min-w-0 font-medium hover:text-primary">
                {r.name_en} <UrduName text={r.name_ur} className="ml-1 font-normal text-muted" />
              </Link>
              <span className="flex shrink-0 items-baseline gap-3">
                <span className="num text-muted">{formatPrice(r.latest.price)}<UnitMark unit={unitOf(r.commodity)} /></span>
                <Change pct={r.change_pct[win]} />
              </span>
            </li>
          ))}
        </ol>
      )}
    </Card>
  )
}
