import { useState } from 'react'
import { useCities, useCommodities, useCompare, useDataHealth } from '../api/hooks'
import { MultiLineChart } from '../components/charts'
import { Card, ChartOrTable, CheckboxChip, EmptyState, ErrorState, FreshnessPill, Loading, PageHeader, Segmented, Table, UrduName } from '../components/ui'
import { formatDate, formatPrice, unitWord, weeksAgo } from '../lib/format'
import { C } from '../lib/chartTheme'
import { byFeatured, marketOf, SCOPE_CITIES } from '../lib/scope'

type Mode = 'cities' | 'commodities'

// a checkbox drawn as a selectable chip; the real checkbox stays visible for clarity

export function Compare() {
  const commodities = useCommodities()
  const cities = useCities()
  const [mode, setMode] = useState<Mode>('cities')
  const [commodity, setCommodity] = useState('tomato')
  const [picked, setPicked] = useState<string[]>([...SCOPE_CITIES])
  const [city, setCity] = useState('lahore')
  const [pickedC, setPickedC] = useState<string[]>(['tomato', 'onion', 'potato'])

  // Which commodity has a price in which city within the compared period: the AMIS series list from Data health
  // (one row per commodity and market, with its latest observation; the database decides, nothing is hard-coded).
  // A pick without a price there is left out, so one missing series never blanks the whole comparison.
  // Until that list loads (or if it fails), nothing is filtered.
  const from = weeksAgo(104)
  const health = useDataHealth()
  const latestOf = new Map((health.data?.series ?? []).filter((s) => s.source === 'amis' && s.price_type === 'wholesale')
    .map((s) => [`${s.commodity}@${s.market}`, s.latest_observation_date]))
  const priced = (cityCode: string, code: string) => {
    if (!health.data) return true
    const latest = latestOf.get(`${code}@${marketOf(cityCode)}`)
    return Boolean(latest && latest >= from)
  }
  const pickedOk = picked.filter((c) => priced(c, commodity))
  const pickedCOk = pickedC.filter((c) => priced(city, c))

  const params = mode === 'cities'
    ? { commodity, markets: pickedOk.map(marketOf).join(','), freq: 'W', from }
    : { market: marketOf(city), commodities: pickedCOk.join(','), freq: 'W', from }
  const count = mode === 'cities' ? pickedOk.length : pickedCOk.length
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
  const cityC = scopeC.filter((c) => priced(city, c.code))
  // series in different units cannot share a chart: once something is picked, other units are switched off
  const unitOf = (code: string) => scopeC.find((c) => c.code === code)?.default_unit
  const pickedUnit = pickedCOk.length ? unitOf(pickedCOk[0]) : undefined
  const hiddenC = scopeC.length - cityC.length
  // a pick that has no price in the new city is dropped, so the 6-pick limit counts only what is shown
  const pickCity = (c: string) => { setCity(c); setPickedC(pickedC.filter((x) => priced(c, x))) }
  const pickCommodity = (c: string) => { setCommodity(c); setPicked(picked.filter((x) => priced(x, c))) }

  return (
    <div>
      <PageHeader title="Market comparison" intro="Weekly wholesale averages side by side: one commodity across cities, or several commodities in one city." />
      <Card className="mb-5 space-y-5">
        <Segmented label="Compare" value={mode} onChange={setMode} options={[{ value: 'cities', label: 'One commodity, several cities' }, { value: 'commodities', label: 'One city, several commodities' }]} />
        {mode === 'cities' ? (
          <div className="grid gap-5 sm:grid-cols-2">
            <label className="text-sm font-medium"><span className="flex items-baseline justify-between gap-2">Commodity <UrduName text={scopeC.find((c) => c.code === commodity)?.name_ur} className="text-base font-normal" /></span>
              <select className="field mt-1.5" value={commodity} onChange={(e) => pickCommodity(e.target.value)}>
                {scopeC.map((c) => <option key={c.code} value={c.code}>{c.name_en}</option>)}
              </select>
            </label>
            <fieldset className="text-sm"><legend className="font-medium">Cities</legend>
              <div className="mt-2 flex flex-wrap gap-2">
                {SCOPE_CITIES.map((c) => {
                  const ok = priced(c, commodity)
                  return (
                    <CheckboxChip key={c} disabled={!ok} checked={ok && picked.includes(c)} onChange={() => toggle(picked, setPicked, c)}>
                      {cityName(c)}{!ok && <span className="font-normal text-muted">· no price in 2 years</span>}
                    </CheckboxChip>
                  )
                })}
              </div>
            </fieldset>
          </div>
        ) : (
          <div className="grid gap-5 sm:grid-cols-2">
            <div className="text-sm font-medium">City
              <div className="mt-1.5"><Segmented full label="City" value={city} onChange={pickCity} options={SCOPE_CITIES.map((c) => ({ value: c, label: cityName(c) }))} /></div>
            </div>
            <fieldset className="text-sm"><legend className="font-medium">Commodities (2 to 6)</legend>
              <div className="mt-2 flex flex-wrap gap-2">
                {cityC.map((c) => {
                  const other = pickedUnit !== undefined && c.default_unit !== pickedUnit
                  return (
                    <CheckboxChip key={c.code} disabled={other} checked={!other && pickedC.includes(c.code)} onChange={() => toggle(pickedC, setPickedC, c.code)}>
                      {c.name_en} <UrduName text={c.name_ur} className="text-sm text-muted" />
                      {other && <span className="font-normal text-muted">· priced per {unitWord(c.default_unit)}</span>}
                    </CheckboxChip>
                  )
                })}
              </div>
              {hiddenC > 0 && <p className="mt-2 text-xs font-normal text-muted">{hiddenC} more {hiddenC === 1 ? 'commodity has' : 'commodities have'} no AMIS price in {cityName(city)} in the last two years, so {hiddenC === 1 ? 'it is' : 'they are'} not listed.</p>}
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
              title={`Weekly average price, last 2 years (Rs/${unitWord(q.data.series[0]?.unit)})`}
              chart={<MultiLineChart label="Comparison chart" data={q.data.points.map((p) => ({ ...p, x: String(p.period_end ?? p.period_start ?? p.date) }))}
                series={q.data.series.map((s) => ({ key: s.id, name: label(s.id) }))} endLabels />}
              table={<Table caption="Comparison" head={['Week ending', ...q.data.series.map((s) => label(s.id))]} align={['left', ...q.data.series.map(() => 'right' as const)]}
                rows={[...q.data.points].reverse().map((p) => [formatDate(String(p.period_end ?? p.period_start)), ...q.data!.series.map((s) => formatPrice(p[s.id] as number | null))])} />}
              footnote={`AMIS Punjab · weekly wholesale average in Rs per ${unitWord(q.data.series[0]?.unit)}. Each line is one AMIS series; weeks without prices stay empty. Only series in the same unit are compared. Different mandis can grade produce differently, so compare levels with care.`}
            />
          </Card>
          <Card>
            <h2 className="section-title mb-3">Latest price of each</h2>
            {/* evenly spaced columns; on phones each series becomes a stacked block */}
            <Table stack className="table-fixed" caption="Latest prices" head={['Series', 'Latest price', 'Observed', 'Freshness']} align={['left', 'right', 'right', 'right']}
              rows={q.data.series.map((s, i) => {
                const c = commodities.data?.find((x) => x.code === s.commodity)
                return [<span className="inline-flex flex-wrap items-center gap-x-2">
                  <span aria-hidden className="h-0.5 w-4 shrink-0 rounded-full" style={{ background: C.series[Math.min(i, C.series.length - 1)] }} />
                  {label(s.id)} {mode === 'commodities' && <UrduName text={c?.name_ur} className="text-sm text-muted" />}</span>,
                  <span className="font-semibold">{formatPrice(s.latest.price)}</span>, formatDate(s.latest.date), <FreshnessPill status={s.freshness.status} ageDays={s.freshness.age_days} />]
              })} />
          </Card>
        </div>
      )}
    </div>
  )
}
