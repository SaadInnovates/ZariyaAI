import { useState } from 'react'
import { useCities, useCommodities, useCompare } from '../api/hooks'
import { MultiLineChart } from '../components/charts'
import { Card, ChartOrTable, EmptyState, ErrorState, FreshnessPill, Loading, PageHeader, Segmented, Table, UrduName } from '../components/ui'
import { formatDate, formatPrice, weeksAgo } from '../lib/format'
import { marketOf, SCOPE_CITIES, SCOPE_COMMODITIES } from '../lib/scope'

type Mode = 'cities' | 'commodities'

export function Compare() {
  const commodities = useCommodities()
  const cities = useCities()
  const [mode, setMode] = useState<Mode>('cities')
  const [commodity, setCommodity] = useState('tomato')
  const [picked, setPicked] = useState<string[]>([...SCOPE_CITIES])
  const [city, setCity] = useState('lahore')
  const [pickedC, setPickedC] = useState<string[]>(['tomato', 'onion', 'potato'])

  const params = mode === 'cities'
    ? { commodity, markets: picked.map(marketOf).join(','), freq: 'W', from: weeksAgo(104) }
    : { market: marketOf(city), commodities: pickedC.join(','), freq: 'W', from: weeksAgo(104) }
  const count = mode === 'cities' ? picked.length : pickedC.length
  const q = useCompare(params, count >= 2)

  const cName = (code: string) => commodities.data?.find((c) => c.code === code)?.name_en ?? code
  const cityName = (code: string) => cities.data?.find((c) => c.code === code)?.name_en ?? code
  const label = (id: string) => {
    const [c, m] = id.split('@')
    return mode === 'cities' ? cityName(m.replace(/_amis$/, '')) : cName(c)
  }
  const toggle = (list: string[], set: (v: string[]) => void, v: string) =>
    set(list.includes(v) ? list.filter((x) => x !== v) : list.length < 6 ? [...list, v] : list)
  const scopeC = (commodities.data ?? []).filter((c) => SCOPE_COMMODITIES.includes(c.code))

  return (
    <div>
      <PageHeader title="Market comparison" intro="Weekly wholesale averages side by side: one commodity across cities, or several commodities in one city." />
      <Card className="mb-4 space-y-3">
        <Segmented label="Compare" value={mode} onChange={setMode} options={[{ value: 'cities', label: 'One commodity, several cities' }, { value: 'commodities', label: 'One city, several commodities' }]} />
        {mode === 'cities' ? (
          <div className="grid gap-3 sm:grid-cols-2">
            <label className="text-sm font-medium"><span className="flex items-baseline justify-between gap-2">Commodity <UrduName text={scopeC.find((c) => c.code === commodity)?.name_ur} className="text-base font-normal" /></span>
              <select className="mt-1 w-full rounded-md border border-border bg-surface px-3 py-2" value={commodity} onChange={(e) => setCommodity(e.target.value)}>
                {scopeC.map((c) => <option key={c.code} value={c.code}>{c.name_en}</option>)}
              </select>
            </label>
            <fieldset className="text-sm"><legend className="font-medium">Cities</legend>
              <div className="mt-1 flex flex-wrap gap-3">
                {SCOPE_CITIES.map((c) => (
                  <label key={c} className="flex items-center gap-1.5"><input type="checkbox" checked={picked.includes(c)} onChange={() => toggle(picked, setPicked, c)} />{cityName(c)}</label>
                ))}
              </div>
            </fieldset>
          </div>
        ) : (
          <div className="grid gap-3 sm:grid-cols-2">
            <div className="text-sm font-medium">City
              <div className="mt-1"><Segmented full label="City" value={city} onChange={setCity} options={SCOPE_CITIES.map((c) => ({ value: c, label: cityName(c) }))} /></div>
            </div>
            <fieldset className="text-sm"><legend className="font-medium">Commodities (2 to 6)</legend>
              <div className="mt-1 flex flex-wrap gap-3">
                {scopeC.map((c) => (
                  <label key={c.code} className="flex items-center gap-1.5"><input type="checkbox" checked={pickedC.includes(c.code)} onChange={() => toggle(pickedC, setPickedC, c.code)} />{c.name_en} <UrduName text={c.name_ur} className="text-sm text-muted" /></label>
                ))}
              </div>
            </fieldset>
          </div>
        )}
      </Card>

      {count < 2 && <EmptyState title="Pick at least two to compare" />}
      {count >= 2 && q.isLoading && <Card><Loading lines={6} /></Card>}
      {count >= 2 && q.isError && <ErrorState error={q.error} onRetry={() => q.refetch()} />}
      {count >= 2 && q.data && (
        <div className="fade-in space-y-4">
          <Card>
            <ChartOrTable
              title="Weekly average price, last 2 years"
              chart={<MultiLineChart label="Comparison chart" data={q.data.points.map((p) => ({ ...p, x: String(p.period_end ?? p.period_start ?? p.date) }))}
                series={q.data.series.map((s) => ({ key: s.id, name: label(s.id) }))} />}
              table={<Table caption="Comparison" head={['Week ending', ...q.data.series.map((s) => label(s.id))]} align={['left', ...q.data.series.map(() => 'right' as const)]}
                rows={[...q.data.points].reverse().map((p) => [formatDate(String(p.period_end ?? p.period_start)), ...q.data!.series.map((s) => formatPrice(p[s.id] as number | null))])} />}
              footnote="AMIS Punjab · weekly wholesale average in Rs per kg. Each line is one AMIS series; weeks without prices stay empty. Different mandis can grade produce differently, so compare levels with care."
            />
          </Card>
          <Card>
            <h2 className="mb-2 text-base font-semibold">Latest price of each</h2>
            {/* four columns are wider than a 390 px phone: the table scrolls, the page does not */}
            <div className="overflow-x-auto">
            <Table caption="Latest prices" head={['Series', 'Latest price', 'Observed', 'Freshness']} align={['left', 'right', 'right', 'right']}
              rows={q.data.series.map((s) => {
                const c = commodities.data?.find((x) => x.code === s.commodity)
                return [<span>{label(s.id)} {mode === 'commodities' && <UrduName text={c?.name_ur} className="ml-1 text-sm text-muted" />}</span>,
                  <span className="font-semibold">{formatPrice(s.latest.price)}</span>, formatDate(s.latest.date), <FreshnessPill status={s.freshness.status} ageDays={s.freshness.age_days} />]
              })} />
            </div>
          </Card>
        </div>
      )}
    </div>
  )
}
