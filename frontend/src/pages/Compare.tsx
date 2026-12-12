import { useState } from 'react'
import { useCities, useCommodities, useCompare } from '../api/hooks'
import { MultiLineChart } from '../components/charts'
import { Card, ChartOrTable, EmptyState, ErrorState, FreshnessPill, Loading, PageHeader, Segmented, Table, UrduName } from '../components/ui'
import { formatDate, formatPrice, weeksAgo } from '../lib/format'
import { byFeatured, marketOf, SCOPE_CITIES } from '../lib/scope'

type Mode = 'cities' | 'commodities'

// a checkbox drawn as a selectable chip; the real checkbox stays visible for clarity
const chip = 'flex cursor-pointer items-center gap-2 rounded-md border border-border-strong bg-surface px-3 py-2 text-sm transition-colors duration-150 hover:border-faint has-[:checked]:border-primary-line has-[:checked]:bg-primary-soft'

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
  const scopeC = (commodities.data ?? []).filter((c) => c.forecast_enabled).sort(byFeatured)   // AMIS city-market commodities

  return (
    <div>
      <PageHeader title="Market comparison" intro="Weekly wholesale averages side by side: one commodity across cities, or several commodities in one city." />
      <Card className="mb-5 space-y-5">
        <Segmented label="Compare" value={mode} onChange={setMode} options={[{ value: 'cities', label: 'One commodity, several cities' }, { value: 'commodities', label: 'One city, several commodities' }]} />
        {mode === 'cities' ? (
          <div className="grid gap-5 sm:grid-cols-2">
            <label className="text-sm font-medium"><span className="flex items-baseline justify-between gap-2">Commodity <UrduName text={scopeC.find((c) => c.code === commodity)?.name_ur} className="text-base font-normal" /></span>
              <select className="field mt-1.5" value={commodity} onChange={(e) => setCommodity(e.target.value)}>
                {scopeC.map((c) => <option key={c.code} value={c.code}>{c.name_en}</option>)}
              </select>
            </label>
            <fieldset className="text-sm"><legend className="font-medium">Cities</legend>
              <div className="mt-2 flex flex-wrap gap-2">
                {SCOPE_CITIES.map((c) => (
                  <label key={c} className={chip}><input type="checkbox" checked={picked.includes(c)} onChange={() => toggle(picked, setPicked, c)} />{cityName(c)}</label>
                ))}
              </div>
            </fieldset>
          </div>
        ) : (
          <div className="grid gap-5 sm:grid-cols-2">
            <div className="text-sm font-medium">City
              <div className="mt-1.5"><Segmented full label="City" value={city} onChange={setCity} options={SCOPE_CITIES.map((c) => ({ value: c, label: cityName(c) }))} /></div>
            </div>
            <fieldset className="text-sm"><legend className="font-medium">Commodities (2 to 6)</legend>
              <div className="mt-2 flex flex-wrap gap-2">
                {scopeC.map((c) => (
                  <label key={c.code} className={chip}><input type="checkbox" checked={pickedC.includes(c.code)} onChange={() => toggle(pickedC, setPickedC, c.code)} />{c.name_en} <UrduName text={c.name_ur} className="text-sm text-muted" /></label>
                ))}
              </div>
            </fieldset>
          </div>
        )}
      </Card>

      {count < 2 && <EmptyState title="Pick at least two to compare">Tick two or more boxes above; up to six lines fit on one chart.</EmptyState>}
      {count >= 2 && q.isLoading && <Card><Loading lines={6} /></Card>}
      {count >= 2 && q.isError && <ErrorState error={q.error} onRetry={() => q.refetch()} />}
      {count >= 2 && q.data && (
        <div className="fade-in space-y-5">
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
            <h2 className="section-title mb-3">Latest price of each</h2>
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
