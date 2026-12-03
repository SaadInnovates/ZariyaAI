import { useState } from 'react'
import { useSeasonality, useTrends } from '../api/hooks'
import { MultiLineChart, SeasonalityChart } from '../components/charts'
import { SeriesPicker } from '../components/SeriesPicker'
import { useSeriesParams } from '../components/useSeriesParams'
import { Card, Change, ChartOrTable, EmptyState, ErrorState, Loading, PageHeader, Segmented, Table } from '../components/ui'
import { formatDate, formatPrice, weeksAgo } from '../lib/format'

const MONTHS = ['Jan', 'Feb', 'Mar', 'Apr', 'May', 'Jun', 'Jul', 'Aug', 'Sep', 'Oct', 'Nov', 'Dec']

export function Analytics() {
  const sel = useSeriesParams()
  const s = { commodity: sel.commodity, market: sel.market }
  const [freq, setFreq] = useState<'W' | 'M'>('W')
  const trends = useTrends(s, freq, weeksAgo(freq === 'W' ? 104 : 260))
  const season = useSeasonality(s)

  return (
    <div>
      <PageHeader title="Price analytics" intro="Trends with a moving average and year-on-year change, and the typical price pattern across the months of the year." />
      <Card className="mb-4"><SeriesPicker commodity={sel.commodity} city={sel.city} onChange={sel.set} /></Card>

      <div className="grid gap-4 lg:grid-cols-2">
        <Card>
          <div className="mb-3"><Segmented label="Trend frequency" value={freq} onChange={setFreq} options={[{ value: 'W', label: 'Weekly (2 years)' }, { value: 'M', label: 'Monthly (5 years)' }]} /></div>
          {trends.isLoading && <Loading lines={6} />}
          {trends.isError && <ErrorState error={trends.error} onRetry={() => trends.refetch()} />}
          {trends.data && (trends.data.points.length === 0 ? <EmptyState title="No prices in this period" /> : (
            <ChartOrTable
              title={`Trend with ${trends.data.moving_average_periods}-${freq === 'W' ? 'week' : 'month'} moving average`}
              chart={<MultiLineChart label="Trend: period average and moving average"
                data={trends.data.points.map((p) => ({ x: (p.period_end ?? p.period_start)!, price: p.price, ma: p.moving_average }))}
                series={[{ key: 'price', name: freq === 'W' ? 'Weekly average' : 'Monthly average' }, { key: 'ma', name: 'Moving average' }]} />}
              table={<Table caption="Trend" head={['Period', 'Average', 'Change', 'Moving avg.', 'vs a year ago']}
                rows={[...trends.data.points].reverse().map((p) => [formatDate(p.period_end ?? p.period_start), formatPrice(p.price), <Change pct={p.pct_change} />, formatPrice(p.moving_average), <Change pct={p.yoy_pct} />])} />}
              footnote="Empty periods stay empty (never filled); the moving average uses the periods that have prices."
            />
          ))}
        </Card>

        <Card>
          {season.isLoading && <Loading lines={6} />}
          {season.isError && <ErrorState error={season.error} onRetry={() => season.refetch()} />}
          {season.data && (season.data.months.length === 0 ? <EmptyState title="Not enough history for a seasonal pattern">{season.data.note}</EmptyState> : (
            <ChartOrTable
              title="Seasonal pattern (100 = yearly average)"
              chart={<SeasonalityChart label="Seasonal index by month" months={season.data.months} />}
              table={<Table caption="Seasonal index" head={['Month', 'Index', 'Lowest', 'Highest', 'Years']}
                rows={season.data.months.map((m) => [MONTHS[m.month - 1], m.index_mean, m.index_min, m.index_max, m.n_years])} />}
              footnote={`Above 100: that month is usually dearer than the year's average. Bars show the range over ${Math.max(...season.data.months.map((m) => m.n_years))} full years. A pattern, not a promise.`}
            />
          ))}
        </Card>
      </div>
    </div>
  )
}
