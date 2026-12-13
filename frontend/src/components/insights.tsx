import { useState } from 'react'
import type { Decomposition, Insights } from '../api/types'
import { MultiLineChart, VolatilityChart } from './charts'
import { C } from '../lib/chartTheme'
import { HeatLegend, SignedLineChart } from './reportCharts'
import { Change, ChartOrTable, EmptyState, ScrollX, Stat, StatGrid, stickyCol, Table } from './ui'
import { darkText, heat } from '../lib/reportFormat'
import { formatCount, formatDate, formatPercent, formatPrice, unitWord } from '../lib/format'

const MONTHS = ['Jan', 'Feb', 'Mar', 'Apr', 'May', 'Jun', 'Jul', 'Aug', 'Sep', 'Oct', 'Nov', 'Dec']
const MONTHS_LONG = ['January', 'February', 'March', 'April', 'May', 'June', 'July', 'August', 'September', 'October', 'November', 'December']

const ordinal = (n: number) => `${n}${n % 100 >= 11 && n % 100 <= 13 ? 'th' : ['th', 'st', 'nd', 'rd'][n % 10] ?? 'th'}`

/** Plain-language reading of the latest price against its own history. */
export function PriceContext({ data }: { data: Insights }) {
  const p = data.position
  const m = data.same_month
  const v = data.volatility.recent
  const monthName = m.month ? MONTHS_LONG[m.month - 1] : ''
  const swing = v.ratio == null ? null : v.ratio > 1.25 ? 'Bigger swings than usual' : v.ratio < 0.8 ? 'Calmer than usual' : 'About as usual'
  return (
    <StatGrid cols={4}>
      <Stat label={`Compared with the last ${p.years} years`}
        value={p.percentile == null ? '—' : `Higher than ${Math.round(p.percentile)} %`}
        sub={p.percentile == null ? undefined : `of ${formatCount(p.n_obs)} days since ${formatDate(p.window_from)}`} />
      <Stat label={`This ${monthName} vs earlier ones`}
        value={<Change pct={m.vs_past_mean_pct} />}
        sub={m.rank && m.n_years > 1 ? `${ordinal(m.rank)} dearest of ${m.n_years} years` : 'no earlier years'} />
      <Stat label={`${p.years}-year range`}
        value={`${formatPrice(p.low)} – ${formatPrice(p.high)}`.replace(/Rs /g, '')}
        sub={p.low_date && p.high_date ? `low ${formatDate(p.low_date)} · high ${formatDate(p.high_date)}` : undefined} />
      <Stat label="Price swings, last 52 weeks"
        value={swing ?? '—'}
        sub={v.volatility_pct == null ? 'too few weeks to tell' : `typical weekly move ${formatPercent(v.volatility_pct)}${v.typical_pct ? ` (usual ${formatPercent(v.typical_pct)})` : ''}`} />
    </StatGrid>
  )
}

/** This calendar month in every year: a compact bar per year, the current (month-to-date) year highlighted. */
export function SameMonthYears({ data }: { data: Insights }) {
  const m = data.same_month
  const years = [...m.years].reverse()
  const max = Math.max(...years.map((y) => y.mean ?? 0), 1)
  if (!m.month || years.length < 2) return <p className="text-sm text-muted">No earlier years with this month to compare with.</p>
  return (
    <ul className="space-y-1.5" aria-label={`${MONTHS_LONG[m.month - 1]} average price by year`}>
      {years.map((y) => (
        <li key={y.year} className="grid grid-cols-[3.25rem_minmax(0,1fr)_5.5rem] items-center gap-3 text-sm">
          <span className={`num ${y.to_date ? 'font-semibold' : 'text-muted'}`}>{y.year}</span>
          <span className="h-2 rounded-full bg-sunken" aria-hidden>
            <span className={`block h-2 rounded-full ${y.to_date ? 'bg-primary-strong' : 'bg-primary-line'}`} style={{ width: `${((y.mean ?? 0) / max) * 100}%` }} />
          </span>
          <span className="num text-right">{formatPrice(y.mean)}{y.to_date && <span className="sr-only"> (month to date)</span>}</span>
        </li>
      ))}
    </ul>
  )
}

/** Year x month grid. Colour = that month against its own year's average (so inflation does not paint every recent
 *  year dark); the number is the month's average price. Empty months stay empty. */
export function YearMonthHeatmap({ data }: { data: Insights }) {
  const [show, setShow] = useState<'price' | 'index'>('price')
  const cells = new Map(data.year_month.map((c) => [`${c.year}-${c.month}`, c]))
  const years = [...new Set(data.year_month.map((c) => c.year))].sort((a, b) => b - a)
  const bg = (idx: number | null) => (idx == null ? undefined : heat(idx - 100, 35))
  return (
    <ChartOrTable
      title="Every month since the data begins"
      chart={
        <div>
          <div className="mb-3 flex flex-wrap items-start justify-between gap-3">
            <HeatLegend below="Cheaper than that year's average" above="Dearer" />
            <button type="button" onClick={() => setShow((s) => (s === 'price' ? 'index' : 'price'))} aria-pressed={show === 'index'}
              className="rounded-md px-2 py-1 text-xs font-medium text-primary hover:bg-primary-soft">
              {show === 'price' ? 'Show index (100 = year average)' : 'Show prices'}
            </button>
          </div>
          <ScrollX>
            <table className="w-full min-w-[40rem] border-separate border-spacing-[2px] text-[0.8125rem] lg:text-[0.75rem]" aria-label="Average price by year and month">
              <thead>
                <tr><th className={`w-12 ${stickyCol}`} />{MONTHS.map((mn) => <th key={mn} scope="col" className="pb-1 font-medium text-muted">{mn}</th>)}</tr>
              </thead>
              <tbody>
                {years.map((y) => (
                  <tr key={y}>
                    <th scope="row" className={`num pr-2 text-right font-medium text-muted ${stickyCol}`}>{y}</th>
                    {MONTHS.map((_, i) => {
                      const c = cells.get(`${y}-${i + 1}`)
                      const dark = c?.index != null && darkText(c.index - 100, 35)
                      return (
                        <td key={i} className={`num h-7 rounded-[3px] text-center ${dark ? 'text-white' : 'text-text'}`}
                          style={{ background: c ? bg(c.index) : 'transparent' }}
                          title={c ? `${MONTHS[i]} ${y}: ${formatPrice(c.mean)} · index ${c.index} · ${c.n_obs} days` : `${MONTHS[i]} ${y}: no prices`}>
                          {c ? (show === 'price' ? Math.round(c.mean ?? 0) : Math.round(c.index ?? 0)) : ''}
                        </td>
                      )
                    })}
                  </tr>
                ))}
              </tbody>
            </table>
          </ScrollX>
        </div>
      }
      table={<Table caption="Monthly average by year" head={['Month', 'Average', 'Index', 'Days']} align={['left', 'right', 'right', 'right']}
        rows={[...data.year_month].reverse().map((c) => [`${MONTHS[c.month - 1]} ${c.year}`, formatPrice(c.mean), c.index ?? '—', c.n_obs])} />}
      footnote={`Numbers: average price per ${unitWord(data.unit)} in that month. Darker blue: dearer than that year's average; grey: cheaper. Blank: AMIS published no price that month. 2008–2018 is one price a week (Wednesdays).`}
    />
  )
}

export function VolatilityPanel({ data }: { data: Insights }) {
  const by = data.volatility.by_year
  return (
    <ChartOrTable
      title="How much the price moves week to week"
      chart={<VolatilityChart label="Typical week-to-week price move by year" years={by} />}
      table={<Table caption="Volatility by year" head={['Year', 'Typical weekly move', 'Weeks']} align={['left', 'right', 'right']}
        rows={[...by].reverse().map((y) => [y.year, formatPercent(y.volatility_pct), y.n_moves])} />}
      footnote={`Standard deviation of week-to-week changes of the weekly average; a year needs 26 weeks with a price the week before. Dark bar: the latest year (may be partial). Higher = riskier to hold stock.`}
    />
  )
}

/** STL split of the weekly price: what is long-run trend, what is the usual yearly pattern, what is left over. */
export function DecompositionPanel({ data }: { data: Decomposition }) {
  if (!data.ok) {
    return <EmptyState title="Not enough continuous weekly prices to split this series">{data.note}. Seasonal crops that AMIS does not publish all year cannot be split this way.</EmptyState>
  }
  const pts = data.points
  const pct = (v: number | null) => (v == null ? '—' : `${Math.round(v * 100)} %`)
  const word = (v: number | null) => (v == null ? '' : v >= 0.6 ? 'strong' : v >= 0.3 ? 'moderate' : 'weak')
  return (
    <div>
      <StatGrid cols={3}>
        <Stat label="Long-run trend" value={`${pct(data.trend_strength)} · ${word(data.trend_strength)}`} sub="share of the movement the slow trend explains" />
        <Stat label="Yearly season" value={`${pct(data.seasonal_strength)} · ${word(data.seasonal_strength)}`} sub="share the usual yearly pattern explains" />
        <Stat label="Seasonal swing" value={data.seasonal_range == null ? '—' : `Rs ${Math.round(data.seasonal_range)}`} sub="usual gap between the dearest and cheapest weeks" />
      </StatGrid>
      <div className="mt-5 grid gap-5 lg:grid-cols-3">
        <figure className="m-0">
          <figcaption className="mb-2 text-sm font-medium">1. Price and its slow trend</figcaption>
          <MultiLineChart label="Weekly price and its trend"
            data={pts.map((p) => ({ x: p.week_end, price: p.price, trend: p.trend }))}
            series={[{ key: 'price', name: 'Weekly average', color: C.series[3], width: 1.5 }, { key: 'trend', name: 'Trend', color: C.primary, width: 2.5 }]} />
        </figure>
        <figure className="m-0">
          <figcaption className="mb-2 text-sm font-medium">2. The usual yearly pattern (Rs/{unitWord(data.unit)} above or below the trend)</figcaption>
          <SignedLineChart label="Seasonal part of the price" name="Season" data={pts.map((p) => ({ x: p.week_end, v: p.seasonal }))} height={300} />
        </figure>
        <figure className="m-0">
          <figcaption className="mb-2 text-sm font-medium">3. What is left: shocks the trend and season do not explain</figcaption>
          <SignedLineChart label="Remainder of the price" name="Rest" data={pts.map((p) => ({ x: p.week_end, v: p.remainder }))} height={300} />
        </figure>
      </div>
      <p className="mt-3 border-t border-border pt-3 text-xs text-muted">
        Seasonal-trend split (STL) of the weekly average, {formatDate(data.from)} – {formatDate(data.to)} ({data.weeks} weeks): price = trend + yearly pattern + rest.
        {data.bridged_weeks > 0 && ` ${data.bridged_weeks} week${data.bridged_weeks > 1 ? 's' : ''} without a price ${data.bridged_weeks > 1 ? 'were' : 'was'} bridged with a straight line for the calculation only (not shown as prices).`}
        {' '}Big spikes in panel 3 are unusual weeks (floods, strikes, imports); the split describes the past and does not explain causes.
      </p>
    </div>
  )
}
