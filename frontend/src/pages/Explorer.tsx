import { useState } from 'react'
import { ApiError } from '../api/client'
import { useCommodities, useHistory, useSummary } from '../api/hooks'
import { PriceChart } from '../components/charts'
import { SeriesPicker } from '../components/SeriesPicker'
import { useSeriesParams } from '../components/useSeriesParams'
import { PriceHero } from '../components/PriceHero'
import { Card, Change, ChartOrTable, EmptyState, ErrorState, Loading, PageHeader, ScopeBar, Segmented, Stat, StatGrid, Table } from '../components/ui'
import { formatDate, formatPrice, plainNote, pointDate, titleCase, unitWord, weeksAgo } from '../lib/format'

type Freq = 'D' | 'W' | 'M'
type Range = '1y' | '3y' | 'all'
const RANGE_WEEKS: Record<Range, number | undefined> = { '1y': 52, '3y': 156, all: undefined }

export function Explorer() {
  const sel = useSeriesParams()
  const [freq, setFreq] = useState<Freq>('W')
  const [range, setRange] = useState<Range>('1y')
  const s = { commodity: sel.commodity, market: sel.market }
  const summary = useSummary(s)
  const weeks = RANGE_WEEKS[range]
  const history = useHistory(s, freq, weeks ? weeksAgo(weeks) : undefined)
  const commodities = useCommodities()
  const commodity = commodities.data?.find((c) => c.code === sel.commodity)
  const notFound = summary.error instanceof ApiError && summary.error.status === 404

  return (
    <div>
      <PageHeader title="Commodity explorer" intro="Price history of one commodity in one mandi: daily as published, or as weekly and monthly averages." />
      <ScopeBar><div className="w-full lg:max-w-[48rem]"><SeriesPicker commodity={sel.commodity} city={sel.city} onChange={sel.set} /></div></ScopeBar>

      {summary.isLoading && <Card><Loading lines={4} /></Card>}
      {notFound && <EmptyState title="No AMIS prices for this commodity in this city">{summary.error?.message} Pick another commodity or city above.</EmptyState>}
      {summary.isError && !notFound && <ErrorState error={summary.error} onRetry={() => summary.refetch()} />}

      {summary.data && (
        <div className="fade-in space-y-5">
          <PriceHero withForecast={false} cityName={titleCase(sel.city)} item={{
            commodity: summary.data.commodity, market: summary.data.market, unit: summary.data.unit,
            name_en: commodity?.name_en ?? titleCase(summary.data.commodity), name_ur: commodity?.name_ur ?? '',
            latest: summary.data.latest, freshness: summary.data.freshness, forecast: null,
            change_7d: { from_date: summary.data.changes['7d'].from_date, abs_change: null, pct_change: summary.data.changes['7d'].pct_change },
          }}>
            <StatGrid>
              <Stat label="7 days" value={<Change pct={summary.data.changes['7d'].pct_change} />} sub={summary.data.changes['7d'].from_date ? `from ${formatDate(summary.data.changes['7d'].from_date)}` : 'no comparable day'} />
              <Stat label="30 days" value={<Change pct={summary.data.changes['30d'].pct_change} />} />
              <Stat label="1 year" value={<Change pct={summary.data.changes['365d'].pct_change} />} />
              <Stat label="30-day average" value={formatPrice(summary.data.moving_average['30d'])} />
              <Stat label="Lowest, last year" value={formatPrice(summary.data.last_365d.min)} sub={formatDate(summary.data.last_365d.min_date)} />
              <Stat label="Highest, last year" value={formatPrice(summary.data.last_365d.max)} sub={formatDate(summary.data.last_365d.max_date)} />
              <Stat label="Days with a price" value={`${Math.round(summary.data.coverage.share_days_observed * 100)}%`} sub={`since ${formatDate(summary.data.coverage.first_date)}`} />
              <Stat label="Longest gap" value={`${summary.data.coverage.longest_gap_days} days`} />
            </StatGrid>
          </PriceHero>

          <Card>
            <div className="mb-5 flex flex-wrap gap-2">
              <Segmented size="sm" label="Frequency" value={freq} onChange={setFreq} options={[{ value: 'D', label: 'Daily' }, { value: 'W', label: 'Weekly' }, { value: 'M', label: 'Monthly' }]} />
              <Segmented size="sm" label="Period" value={range} onChange={setRange} options={[{ value: '1y', label: '1 year' }, { value: '3y', label: '3 years' }, { value: 'all', label: 'All' }]} />
            </div>
            {history.isLoading && <Loading lines={6} />}
            {history.isError && <ErrorState error={history.error} onRetry={() => history.refetch()} />}
            {history.data && (history.data.points.length === 0 ? <EmptyState title="No prices in this period" /> : (
              <ChartOrTable
                title={`${freq === 'D' ? 'Daily prices' : freq === 'W' ? 'Weekly average' : 'Monthly average'} (Rs/${unitWord(history.data.unit)})`}
                chart={<PriceChart label={`Price history of ${sel.commodity} in ${sel.city}`} data={history.data.points.map((p) => ({ x: pointDate(p), price: 'isolated_spike' in p && p.isolated_spike ? null : p.price }))} />}
                table={<Table caption="Price history" head={freq === 'D' ? ['Date', 'Price', 'Min', 'Max', 'Note'] : ['Period', 'Average price', 'Days observed']}
                  rows={[...history.data.points].reverse().map((p) => 'date' in p
                    ? [formatDate(p.date), formatPrice(p.price), formatPrice(p.min), formatPrice(p.max), p.isolated_spike ? 'likely entry error, excluded' : p.quality_status === 'suspect' ? 'suspect' : '']
                    : [formatDate(pointDate(p)), formatPrice(p.price), p.n_obs])} />}
                footnote={`AMIS Punjab, wholesale. ${plainNote(history.data.note).charAt(0).toUpperCase()}${plainNote(history.data.note).slice(1)}.${summary.data.isolated_spikes_excluded ? ` ${summary.data.isolated_spikes_excluded} isolated one-day spikes (likely data-entry errors) are left out.` : ''}`}
              />
            ))}
          </Card>
        </div>
      )}
    </div>
  )
}
