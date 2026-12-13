import { useMemo, useState } from 'react'
import { useMarketReport, useSeriesReport } from '../api/hooks'
import type { MarketReport, ReportCommodity, SeriesReport } from '../api/types'
import { MultiLineChart } from '../components/charts'
import { DrawdownChart, GrowthRiskChart, HeatGrid, HeatLegend, MovesHistogram, PctLineChart, RankedBars, YearlyRangeChart } from '../components/reportCharts'
import { pct } from '../lib/reportFormat'
import { SeriesPicker } from '../components/SeriesPicker'
import { useSeriesParams } from '../components/useSeriesParams'
import { Card, ChartOrTable, EmptyState, ErrorState, Loading, PageHeader, ScopeBar, SectionIndex, sectionAnchor, Segmented, Stat, StatGrid, Table } from '../components/ui'
import { formatCount, formatDate, formatDecimal, formatPercent, formatPrice, MINUS, titleCase, unitWord } from '../lib/format'
import { cityOf } from '../lib/scope'

const MONTHS = ['Jan', 'Feb', 'Mar', 'Apr', 'May', 'Jun', 'Jul', 'Aug', 'Sep', 'Oct', 'Nov', 'Dec']
const HOLDS = [1, 2, 3, 6]

/** Planning views for farmers and traders (when to sell, whether storing pays, where to sell) and for investors
 *  (growth, risk, drawdowns, what moves together). Everything is computed from observed AMIS prices; past patterns
 *  are described as patterns, never as promises. */
export function Report() {
  const sel = useSeriesParams()
  const market = useMarketReport(sel.market)
  const series = useSeriesReport({ commodity: sel.commodity, market: sel.market })
  const city = titleCase(cityOf(sel.market))

  return (
    <div>
      <PageHeader title="Market report"
        intro="Eighteen years of AMIS mandi prices turned into planning charts: when each crop is usually dear or cheap, whether storing it has paid, which city pays more, and how much each price grows and swings." />
      <ScopeBar><div className="w-full lg:max-w-[48rem]"><SeriesPicker commodity={sel.commodity} city={sel.city} onChange={sel.set} /></div></ScopeBar>
      <SectionIndex items={[
        { id: 'calendar', label: 'Crop calendar' }, { id: 'risk', label: 'Growth and risk' }, { id: 'growth', label: 'Growth' },
        { id: 'together', label: 'Move together' }, { id: 'detail', label: 'One commodity' }, { id: 'storage', label: 'Storage' }, { id: 'cities', label: 'Cities' },
      ]} />

      <h2 className="mb-3 display text-xl">The whole {city} mandi</h2>
      {market.isLoading && <Card className="mb-5"><Loading label="Building the report" lines={8} /><p className="mt-3 text-sm text-muted">Reading every price since 2008 for every commodity. The first load can take about half a minute; after that it is quick.</p></Card>}
      {market.isError && <ErrorState error={market.error} onRetry={() => market.refetch()} />}
      {market.data && <MarketSection data={market.data} onPick={(c) => sel.set({ commodity: c })} />}

      <h2 id="detail" className={`mb-3 mt-8 display text-xl ${sectionAnchor}`}>One commodity in detail</h2>
      {series.isLoading && <Card><Loading lines={8} /></Card>}
      {series.isError && <ErrorState error={series.error} onRetry={() => series.refetch()} />}
      {series.data && <SeriesSection data={series.data} name={market.data?.commodities.find((c) => c.commodity === sel.commodity)?.name_en ?? titleCase(sel.commodity)} />}

      <p className="mt-6 text-xs text-muted">
        Source: AMIS Punjab wholesale prices in the unit AMIS publishes (per kg for almost every commodity), observed days only (2008–2018 one price a week); likely data-entry spikes left out.
        These are past patterns, not predictions: storage costs, losses, transport and inflation are not counted. Not financial advice.
      </p>
    </div>
  )
}

// ------------------------------------------------------------------ whole market

function MarketSection({ data, onPick }: { data: MarketReport; onPick: (c: string) => void }) {
  const [category, setCategory] = useState('all')
  const [growthSpan, setGrowthSpan] = useState<'5' | '10'>('5')
  const categories = useMemo(() => [...new Set(data.commodities.map((c) => c.category))].sort(), [data])
  const rows = data.commodities.filter((c) => category === 'all' || c.category === category)
  const byName = Object.fromEntries(data.commodities.map((c) => [c.commodity, c]))
  const seasonal = rows.filter((c) => c.seasonal.months.length === 12).sort((a, b) => (b.seasonal.swing_pct ?? 0) - (a.seasonal.swing_pct ?? 0))
  const growthKey = growthSpan === '5' ? 'growth_5y_pct' : 'growth_10y_pct'
  const growth = rows.filter((c) => c[growthKey] != null).map((c) => ({ name: c.name_en, v: c[growthKey] as number })).sort((a, b) => b.v - a.v)
  const scatter = rows.filter((c) => c.growth_5y_pct != null && c.volatility_3y_pct != null && c.freshness !== 'stale')
    .map((c) => ({ name: c.name_en, x: c.volatility_3y_pct!, y: c.growth_5y_pct!, group: titleCase(c.category) }))
  const steady = [...scatter].sort((a, b) => b.y / Math.max(b.x, 0.5) - a.y / Math.max(a.x, 0.5)).slice(0, 3)

  return (
    <>
      {categories.length > 1 && (
        <div className="mb-4">
          <Segmented size="sm" label="Category" value={category} onChange={setCategory}
            options={[{ value: 'all', label: 'All' }, ...categories.map((c) => ({ value: c, label: titleCase(c) }))]} />
        </div>
      )}

      <Card className={`mb-5 ${sectionAnchor}`} id="calendar">
        <ChartOrTable
          title="Crop calendar: when each price is usually high or low"
          chart={seasonal.length === 0 ? <EmptyState title="No commodity here has 3 full years of prices" /> : (<>
            <HeatLegend below="Cheaper than its yearly average" above="Dearer" />
            <HeatGrid label="Seasonal index by commodity and month" cols={[...MONTHS, 'Swing']} rowHead="Commodity (biggest swing first)" scale={35} minWidth="44rem"
              format={(v) => `${Math.round(v + 100)}`}
              rows={seasonal.map((c) => ({
                key: c.commodity,
                head: <button type="button" className="text-left hover:text-primary hover:underline" onClick={() => onPick(c.commodity)}>{c.name_en}</button>,
                cells: [
                  ...c.seasonal.months.map((m) => ({ v: m.index == null ? null : m.index - 100, title: `${c.name_en}, ${MONTHS[m.month - 1]}: ${m.index} (100 = yearly average, ${c.seasonal.n_years} years)` })),
                  { v: null, text: `${Math.round(c.seasonal.swing_pct ?? 0)} pts`, title: 'Dearest month minus cheapest month, in index points' },
                ],
              }))} />
          </>)}
          table={<Table caption="Crop calendar" head={['Commodity', 'Usually dearest', 'Usually cheapest', 'Swing', 'Years']} align={['left', 'left', 'left', 'right', 'right']}
            rows={seasonal.map((c) => [c.name_en, MONTHS[(c.seasonal.dearest_month ?? 1) - 1], MONTHS[(c.seasonal.cheapest_month ?? 1) - 1], `${c.seasonal.swing_pct} pts`, c.seasonal.n_years])} />}
          footnote="100 = that year's average price. Blue: usually dearer than average that month (a better time to sell); grey: usually cheaper (a better time to buy). Averaged over every full year of prices. Seasonal crops without 12 months of prices a year are not shown. Click a name to see it in detail below."
        />
      </Card>

      <div className="mb-5 grid items-start gap-5">
        <Card className={sectionAnchor} id="risk">
          <ChartOrTable
            title="Growth against risk"
            chart={scatter.length === 0 ? <EmptyState title="Not enough history" /> : <GrowthRiskChart label="Growth per year against weekly price swings, by commodity" points={scatter} />}
            table={<Table caption="Growth and risk" head={['Commodity', 'Growth / year (5 y)', 'Weekly move (3 y)']} align={['left', 'right', 'right']}
              rows={scatter.sort((a, b) => b.y - a.y).map((p) => [p.name, pct(p.y), formatPercent(p.x)])} />}
            footnote={`Up = prices grew faster over the last 5 years; right = bigger week-to-week swings. ${steady.length ? `Best growth for the risk taken: ${steady.map((s) => s.name).join(', ')}.` : ''} Commodities without a recent price are left out. Growth is in rupees, before inflation.`}
          />
        </Card>
        <Card className={sectionAnchor} id="growth">
          <div className="mb-3 flex items-center justify-between gap-3">
            <h3 className="section-title">Long-run price growth</h3>
            <Segmented size="sm" label="Period" value={growthSpan} onChange={setGrowthSpan} options={[{ value: '5', label: '5 years' }, { value: '10', label: '10 years' }]} />
          </div>
          {growth.length === 0 ? <EmptyState title="Not enough history" /> : <RankedBars label={`Growth per year over ${growthSpan} years`} data={growth} valueName="Growth per year" />}
          <p className="mt-3 border-t border-border pt-3 text-xs text-muted">Compound growth per year: average of the last 12 months against the same 12 months {growthSpan} years earlier. Pakistan's general inflation is not taken out.</p>
        </Card>
      </div>

      <Card className={`mb-5 ${sectionAnchor}`} id="together">
        <ChartOrTable
          title="Which prices move together"
          chart={data.correlation.commodities.length < 2 ? <EmptyState title="Too few commodities with recent weekly prices" /> : (
            <><HeatLegend below="Move in opposite directions" above="Move together" />
            <HeatGrid label="Correlation of weekly price moves" cols={data.correlation.commodities.map((c) => short(byName[c]))} scale={1} minWidth="52rem"
              format={(v) => formatDecimal(v, 2).replace(/^(-?)0\./, '$1.').replace('-', MINUS)}
              rows={data.correlation.commodities.map((a, i) => ({
                key: a, head: byName[a]?.name_en ?? a,
                cells: data.correlation.matrix[i].map((v, j) => ({ v: i === j ? null : v, text: i === j ? '—' : undefined,
                  title: `${byName[a]?.name_en} and ${byName[data.correlation.commodities[j]]?.name_en}: ${v ?? 'too few common weeks'}` })),
              }))} /></>
          )}
          table={<Table caption="Correlations" head={['Pair', 'Correlation']} align={['left', 'right']}
            rows={pairs(data).slice(0, 30).map((p) => [`${p.a} and ${p.b}`, formatDecimal(p.v).replace('-', MINUS)])} />}
          footnote={`Correlation of week-to-week price changes since ${formatDate(data.correlation.since)}: 1 = always move together, 0 = unrelated, below 0 = tend to move opposite. Blue = together, grey = opposite. Useful for spreading risk across crops. Moving together does not mean one causes the other.`}
        />
      </Card>
    </>
  )
}

const short = (c: ReportCommodity | undefined) => (c ? c.name_en.replace(/\s*\(.*\)$/, '').split(' ').slice(0, 2).join(' ') : '')

function pairs(data: MarketReport) {
  const cs = data.correlation.commodities
  const out: Array<{ a: string; b: string; v: number }> = []
  cs.forEach((a, i) => cs.forEach((b, j) => {
    const v = data.correlation.matrix[i][j]
    if (j > i && v != null) out.push({ a: titleCase(a), b: titleCase(b), v })
  }))
  return out.sort((x, y) => Math.abs(y.v) - Math.abs(x.v))
}

// ------------------------------------------------------------------ one commodity

function SeriesSection({ data, name }: { data: SeriesReport; name: string }) {
  const [hold, setHold] = useState('3')
  const store = data.storage.filter((s) => s.hold === Number(hold))
  const best = [...store].filter((s) => s.n_years >= 5).sort((a, b) => (b.median_pct ?? -1e9) - (a.median_pct ?? -1e9))[0]
  const p = data.moves.percentiles
  const markets = data.cities.markets
  const cheapest = [...data.cities.summary].sort((a, b) => (b.share_cheapest_pct ?? 0) - (a.share_cheapest_pct ?? 0))[0]
  const dearest = [...data.cities.summary].sort((a, b) => (b.mean_gap_vs_cheapest_pct ?? 0) - (a.mean_gap_vs_cheapest_pct ?? 0))[0]

  return (
    <>
      <div className="mb-5">
        <StatGrid cols={4}>
          <Stat label={`Best month to buy for ${hold} months of storage`} value={best ? `${MONTHS[best.month - 1]} (historically)` : '—'}
            sub={best ? `median ${pct(best.median_pct)}; the price rose in ${best.share_up} % of ${best.n_years} years` : 'not enough years'} />
          <Stat label="Normal week (9 in 10 weeks)" value={p.p5 != null ? `${pct(p.p5, 0)} to ${pct(p.p95, 0)}` : '—'}
            sub={`${formatCount(data.moves.n)} weekly moves`} />
          <Stat label="Below its all-time high" value={data.drawdown.current_pct != null ? pct(data.drawdown.current_pct) : '—'}
            sub={data.drawdown.worst_pct != null ? `deepest ${pct(data.drawdown.worst_pct, 0)} (${formatDate(data.drawdown.worst_week)})` : undefined} />
          <Stat label="City that pays most" value={dearest && markets.length > 1 ? titleCase(cityOf(dearest.market)) : '—'}
            sub={dearest && markets.length > 1 ? `${pct(dearest.mean_gap_vs_cheapest_pct)} vs cheapest on average` : 'only one market has this'} />
        </StatGrid>
      </div>

      <Card className={`mb-5 ${sectionAnchor}`} id="storage">
        <div className="mb-3 flex flex-wrap items-center justify-between gap-3">
          <h3 className="section-title">Has storing {name} paid? Bought in one month, sold later</h3>
          <Segmented size="sm" label="Hold for" value={hold} onChange={setHold} options={HOLDS.map((h) => ({ value: String(h), label: `${h} month${h > 1 ? 's' : ''}` }))} />
        </div>
        <HeatLegend below="Price fell" above="Price rose" />
        <HeatGrid label={`Price change after storing for ${hold} months, by buying month`} cols={MONTHS} rowHead="" scale={40} minWidth="40rem"
          format={(v) => pct(v, 0)}
          rows={[
            { key: 'median', head: 'Typical change', cells: MONTHS.map((_, i) => { const s = store.find((x) => x.month === i + 1); return { v: s?.median_pct ?? null, title: s ? `Buy in ${MONTHS[i]}, sell ${hold} months later: median ${pct(s.median_pct)}, mean ${pct(s.mean_pct)} over ${s.n_years} years` : 'no data' } }) },
            { key: 'up', head: 'Years it rose', cells: MONTHS.map((_, i) => { const s = store.find((x) => x.month === i + 1); return { v: s?.share_up == null ? null : (s.share_up - 50) * 0.8, text: s?.share_up == null ? '' : `${s.share_up}%`, title: s ? `${s.share_up} % of ${s.n_years} years` : 'no data' } }) },
          ]} />
        <p className="mt-3 border-t border-border pt-3 text-xs text-muted">
          Change from the buying month's average price to the average {hold} month{Number(hold) > 1 ? 's' : ''} later, over every year with both months. Blue: usually gained; grey: usually lost.
          Storage cost, weight loss, spoilage and interest are not included: a small gain can still be a loss.
        </p>
      </Card>

      <div className="mb-5 grid items-start gap-5 lg:grid-cols-2">
        <Card>
          <ChartOrTable title="Every year's price range"
            chart={<YearlyRangeChart label="Lowest to highest price and the average, by year" years={data.yearly} />}
            table={<Table caption="Yearly range" head={['Year', 'Lowest', 'Average', 'Highest', 'Days']} align={['left', 'right', 'right', 'right', 'right']}
              rows={[...data.yearly].reverse().map((y) => [y.year, formatPrice(y.min), formatPrice(y.mean), formatPrice(y.max), y.n_obs])} />}
            footnote="Bar: lowest to highest observed price in the year; line: the yearly average. The latest year is partial." />
        </Card>
        <Card>
          <ChartOrTable title="How far below its peak"
            chart={<DrawdownChart label="Weekly price below its highest point so far, last 10 years" points={data.drawdown.points} />}
            table={<Table caption="Drawdown" head={['Week', 'Price', 'Below peak']} align={['left', 'right', 'right']}
              rows={[...data.drawdown.points].reverse().slice(0, 104).map((d) => [formatDate(d.week_end), formatPrice(d.price), pct(d.drawdown_pct)])} />}
            footnote="0 % = at a new high; −50 % = half the highest weekly price seen so far. Shows how deep and long price falls have been. Last 10 years; the peak counts the whole history." />
        </Card>
      </div>

      <div className="mb-5 grid items-start gap-5 lg:grid-cols-2">
        <Card>
          <ChartOrTable title="How big a normal week's move is"
            chart={data.moves.n === 0 ? <EmptyState title="Too few weeks" /> : <MovesHistogram label="Share of weeks by size of the weekly price move" bins={data.moves.bins} />}
            table={<Table caption="Weekly moves" head={['Move', 'Weeks']} align={['left', 'right']}
              rows={data.moves.bins.map((b) => [b.from == null ? `below ${b.to} %` : b.to == null ? `${b.from} % or more` : `${b.from} to ${b.to} %`, b.count])} />}
            footnote={`Week-to-week change of the weekly average. Half of all weeks fall between ${pct(p.p25, 0)} and ${pct(p.p75, 0)}; ${data.moves.share_up ?? '—'} % of weeks went up, ${data.moves.share_flat ?? '—'} % were unchanged.`} />
        </Card>
        <Card>
          <ChartOrTable title="Gap between AMIS's lowest and highest price of the day"
            chart={data.min_max_spread.points.length === 0 ? <EmptyState title="No min / max prices" /> : <PctLineChart label="Daily max minus min, as % of the fair-quality price, monthly" name="Max − min" data={data.min_max_spread.points.map((x) => ({ x: x.month, v: x.spread_pct }))} />}
            table={<Table caption="Min-max gap" head={['Month', 'Gap']} align={['left', 'right']}
              rows={[...data.min_max_spread.points].reverse().map((x) => [formatDate(x.month), `${x.spread_pct} %`])} />}
            footnote={`A wide gap means good quality fetches clearly more than poor quality: grading and sorting pays more. Typical gap: ${data.min_max_spread.median_pct ?? '—'} % of the fair-quality price. Last 5 years.`} />
        </Card>
      </div>

      {markets.length > 1 && (
        <Card className={`mb-5 ${sectionAnchor}`} id="cities">
          <ChartOrTable title={`${name} in each city (Rs/${unitWord(data.unit)})`}
            chart={<MultiLineChart label="Weekly average price in each city, last 3 years"
              data={data.cities.points.map((pt) => ({ x: pt.week_end, ...Object.fromEntries(markets.map((m) => [m, pt[m] as number | null])) }))}
              series={markets.map((m) => ({ key: m, name: titleCase(cityOf(m)) }))} endLabels />}
            table={<Table caption="Cities" head={['City', 'Average', 'Cheapest in', 'Above the cheapest']} align={['left', 'right', 'right', 'right']}
              rows={data.cities.summary.map((c) => [titleCase(cityOf(c.market)), formatPrice(c.mean), `${c.share_cheapest_pct ?? '—'} % of weeks`, pct(c.mean_gap_vs_cheapest_pct)])} />}
            footnote={`Weekly averages, last 3 years. ${cheapest ? `${titleCase(cityOf(cheapest.market))} was the cheapest in ${cheapest.share_cheapest_pct} % of ${cheapest.weeks_compared} weeks with prices in every city.` : ''} Transport cost between cities is not counted.`} />
        </Card>
      )}
    </>
  )
}
