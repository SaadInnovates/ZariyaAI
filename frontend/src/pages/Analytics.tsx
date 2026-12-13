import { useState } from 'react'
import { useDecomposition, useInsights, useSeasonality, useTrends } from '../api/hooks'
import { DecompositionPanel, PriceContext, SameMonthYears, VolatilityPanel, YearMonthHeatmap } from '../components/insights'
import { MultiLineChart, SeasonalityChart } from '../components/charts'
import { C } from '../lib/chartTheme'
import { SeriesPicker } from '../components/SeriesPicker'
import { useSeriesParams } from '../components/useSeriesParams'
import { Card, Change, ChartOrTable, EmptyState, ErrorState, Loading, PageHeader, ScopeBar, SectionIndex, sectionAnchor, Segmented, Table } from '../components/ui'
import { formatCount, formatDate, formatMonth, formatPrice, titleCase, weeksAgo, unitWord } from '../lib/format'
import { cityOf } from '../lib/scope'

const MONTHS = ['Jan', 'Feb', 'Mar', 'Apr', 'May', 'Jun', 'Jul', 'Aug', 'Sep', 'Oct', 'Nov', 'Dec']

export function Analytics() {
  const sel = useSeriesParams()
  const s = { commodity: sel.commodity, market: sel.market }
  const [freq, setFreq] = useState<'W' | 'M'>('W')
  const trends = useTrends(s, freq, weeksAgo(freq === 'W' ? 104 : 260))
  const monthly = useTrends(s, 'M', weeksAgo(260))   // same query as the "Monthly" view, so it is cached
  const season = useSeasonality(s)
  const insights = useInsights(s)
  const decomp = useDecomposition(s)
  const periodName = freq === 'W' ? 'week' : 'month'

  return (
    <div>
      <PageHeader title="Price analytics" intro="Today's price against its whole history, trends with a moving average, the typical pattern across the year, and how jumpy the price is." />
      <ScopeBar><div className="w-full lg:max-w-[48rem]"><SeriesPicker commodity={sel.commodity} city={sel.city} onChange={sel.set} /></div></ScopeBar>
      <SectionIndex items={[
        { id: 'context', label: 'In context' }, { id: 'trend', label: 'Trend' }, { id: 'season', label: 'Season' },
        { id: 'years', label: 'Year on year' }, { id: 'swings', label: 'Swings' }, { id: 'months', label: 'Every month' }, { id: 'split', label: 'What moves it' },
      ]} />

      <section id="context" aria-labelledby="context-h" className={`mb-5 ${sectionAnchor}`}>
        <h2 id="context-h" className="section-title mb-3">Today's price in context</h2>
        {insights.isLoading && <Card><Loading lines={3} /></Card>}
        {insights.isError && <ErrorState error={insights.error} onRetry={() => insights.refetch()} />}
        {insights.data && (
          <>
            <PriceContext data={insights.data} />
            <p className="mt-2 text-xs text-muted">
              Latest AMIS price {formatPrice(insights.data.position.latest)} on {formatDate(insights.data.position.latest_date)} ({insights.data.freshness.status.replace('_', ' ')}).
              History {formatDate(insights.data.history.first_date)} – {formatDate(insights.data.history.last_date)}, {formatCount(insights.data.history.n_obs)} observed days;
              record high {formatPrice(insights.data.history.all_time_high)} ({formatDate(insights.data.history.all_time_high_date)}), record low {formatPrice(insights.data.history.all_time_low)} ({formatDate(insights.data.history.all_time_low_date)}).
              {insights.data.isolated_spikes_excluded > 0 && ` ${insights.data.isolated_spikes_excluded} likely data-entry spikes left out.`}
            </p>
          </>
        )}
      </section>

      <Card className={`mb-5 ${sectionAnchor}`} id="trend">
        <div className="mb-5"><Segmented size="sm" label="Trend frequency" value={freq} onChange={setFreq} options={[{ value: 'W', label: 'Weekly (2 years)' }, { value: 'M', label: 'Monthly (5 years)' }]} /></div>
        {trends.isLoading && <Loading lines={6} />}
        {trends.isError && <ErrorState error={trends.error} onRetry={() => trends.refetch()} />}
        {trends.data && (trends.data.points.length === 0 ? <EmptyState title="No prices in this period" /> : (
          <ChartOrTable
            title={`Trend with ${trends.data.moving_average_periods}-${periodName} moving average (Rs/${unitWord(trends.data.unit)})`}
            chart={<MultiLineChart label="Trend: period average and moving average"
              data={trends.data.points.map((p) => ({ x: (p.period_end ?? p.period_start)!, price: p.price, ma: p.moving_average }))}
              series={[
                { key: 'price', name: freq === 'W' ? 'Weekly average' : 'Monthly average', color: C.series[3], width: 1.5 },
                { key: 'ma', name: `${trends.data.moving_average_periods}-${periodName} moving average`, color: C.primary, width: 2.5 },
              ]} />}
            table={<Table caption="Trend" head={['Period', 'Average', 'Change', 'Moving avg.', 'vs a year ago']} align={['left', 'right', 'right', 'right', 'right']}
              rows={[...trends.data.points].reverse().map((p) => [formatDate(p.period_end ?? p.period_start), formatPrice(p.price), <Change pct={p.pct_change} />, formatPrice(p.moving_average), <Change pct={p.yoy_pct} />])} />}
            footnote={`AMIS Punjab · wholesale, ${titleCase(cityOf(trends.data.market))} · ${periodName}ly average of observed days. Empty periods stay empty (never filled); the moving average uses the periods that have prices.`}
          />
        ))}
      </Card>

      <Card className={`mb-5 ${sectionAnchor}`} id="season">
        {season.isLoading && <Loading lines={6} />}
        {season.isError && <ErrorState error={season.error} onRetry={() => season.refetch()} />}
        {season.data && (season.data.months.length === 0 ? <EmptyState title="Not enough history for a seasonal pattern">{season.data.note}</EmptyState> : (
          <ChartOrTable
            title="Seasonal pattern (100 = yearly average)"
            chart={<SeasonalityChart label="Seasonal index by month" months={season.data.months} />}
            table={<Table caption="Seasonal index" head={['Month', 'Index', 'Lowest', 'Highest', 'Years']} align={['left', 'right', 'right', 'right', 'right']}
              rows={season.data.months.map((m) => [MONTHS[m.month - 1], m.index_mean, m.index_min, m.index_max, m.n_years])} />}
            footnote={`Dark blue: that month is usually dearer than the year's average; pale blue: cheaper. Whiskers show the range over ${Math.max(...season.data.months.map((m) => m.n_years))} full years of AMIS prices. A pattern, not a promise.`}
          />
        ))}
      </Card>

      <div id="years" className={`grid items-start gap-5 lg:grid-cols-2 ${sectionAnchor}`}>
        <Card aria-labelledby="yoy-h">
          <h2 id="yoy-h" className="section-title mb-3">Year-on-year change</h2>
          {monthly.isLoading && <Loading lines={6} />}
          {monthly.isError && <ErrorState error={monthly.error} onRetry={() => monthly.refetch()} />}
          {monthly.data && <YoyList points={monthly.data.points} />}
        </Card>

        {insights.data && (
          <Card aria-labelledby="same-month-h">
            <h2 id="same-month-h" className="section-title mb-3">
              {insights.data.same_month.month ? `${MONTHS[insights.data.same_month.month - 1]} in every year` : 'This month in every year'}
            </h2>
            <SameMonthYears data={insights.data} />
            <p className="mt-3 border-t border-border pt-3 text-xs text-muted">Average of observed days in that month; the dark bar is this year, month to date.</p>
          </Card>
        )}
      </div>

      {insights.data && (
        <>
          <Card className={`mt-5 ${sectionAnchor}`} id="swings"><VolatilityPanel data={insights.data} /></Card>
          <Card className={`mt-5 ${sectionAnchor}`} id="months"><YearMonthHeatmap data={insights.data} /></Card>
        </>
      )}

      <Card className={`mt-5 ${sectionAnchor}`} id="split" aria-labelledby="stl-h">
        <h2 id="stl-h" className="section-title mb-1">What moves the price: trend, season and the rest</h2>
        <p className="mb-4 text-sm text-muted">The last five years of weekly prices split into three parts that add up to the price.</p>
        {decomp.isLoading && <Loading lines={6} />}
        {decomp.isError && <ErrorState error={decomp.error} onRetry={() => decomp.refetch()} />}
        {decomp.data && <DecompositionPanel data={decomp.data} />}
      </Card>
    </div>
  )
}

/** The last 12 months that have a year-earlier value; the current month is marked "to date". */
function YoyList({ points }: { points: Array<{ period_start?: string; period_end?: string; yoy_pct: number | null }> }) {
  const [thisMonth] = useState(() => new Date().toISOString().slice(0, 7))
  const rows = points.filter((p) => p.yoy_pct != null && p.period_start).slice(-12).reverse()
  if (rows.length === 0) return <EmptyState title="No year-earlier prices to compare with" />
  return (
    <>
      <ul className="divide-y divide-border">
        {rows.map((p) => (
          <li key={p.period_start} className="flex items-center justify-between py-2.5 text-sm">
            <span>{formatMonth(p.period_start)}{p.period_start!.slice(0, 7) === thisMonth && <span className="text-muted"> (to date)</span>}</span>
            <Change pct={p.yoy_pct} />
          </li>
        ))}
      </ul>
      <p className="mt-3 border-t border-border pt-3 text-xs text-muted">Monthly average compared with the same month a year earlier · AMIS Punjab.</p>
    </>
  )
}
