import { useState } from 'react'
import type { Insights } from '../api/types'
import { VolatilityChart } from './charts'
import { Change, ChartOrTable, Stat, StatGrid, Table } from './ui'
import { formatDate, formatPrice } from '../lib/format'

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
        sub={p.percentile == null ? undefined : `of ${p.n_obs.toLocaleString('en-GB')} days since ${formatDate(p.window_from)}`} />
      <Stat label={`This ${monthName} vs earlier ones`}
        value={<Change pct={m.vs_past_mean_pct} />}
        sub={m.rank && m.n_years > 1 ? `${ordinal(m.rank)} dearest of ${m.n_years} years` : 'no earlier years'} />
      <Stat label={`${p.years}-year range`}
        value={`${formatPrice(p.low)} – ${formatPrice(p.high)}`.replace(/Rs /g, '')}
        sub={p.low_date && p.high_date ? `low ${formatDate(p.low_date)} · high ${formatDate(p.high_date)}` : undefined} />
      <Stat label="Price swings, last 52 weeks"
        value={swing ?? '—'}
        sub={v.volatility_pct == null ? 'too few weeks to tell' : `typical weekly move ${v.volatility_pct.toFixed(1)} %${v.typical_pct ? ` (usual ${v.typical_pct.toFixed(1)} %)` : ''}`} />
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
  const bg = (idx: number | null) => {
    if (idx == null) return undefined
    const d = Math.max(-1, Math.min(1, (idx - 100) / 35))
    return d >= 0 ? `rgb(29 95 174 / ${0.08 + d * 0.8})` : `rgb(83 97 115 / ${0.06 + -d * 0.3})`
  }
  return (
    <ChartOrTable
      title="Every month since the data begins"
      chart={
        <div>
          <div className="mb-3 flex justify-end">
            <button type="button" onClick={() => setShow((s) => (s === 'price' ? 'index' : 'price'))} aria-pressed={show === 'index'}
              className="rounded-md px-2 py-1 text-xs font-medium text-primary hover:bg-primary-soft">
              {show === 'price' ? 'Show index (100 = year average)' : 'Show prices'}
            </button>
          </div>
          <div className="overflow-x-auto">
            <table className="w-full min-w-[40rem] border-separate border-spacing-[2px] text-[0.72rem]" aria-label="Average price by year and month">
              <thead>
                <tr><th className="w-12" />{MONTHS.map((mn) => <th key={mn} scope="col" className="pb-1 font-medium text-muted">{mn}</th>)}</tr>
              </thead>
              <tbody>
                {years.map((y) => (
                  <tr key={y}>
                    <th scope="row" className="num pr-2 text-right font-medium text-muted">{y}</th>
                    {MONTHS.map((_, i) => {
                      const c = cells.get(`${y}-${i + 1}`)
                      const dark = c?.index != null && c.index > 125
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
          </div>
        </div>
      }
      table={<Table caption="Monthly average by year" head={['Month', 'Average', 'Index', 'Days']} align={['left', 'right', 'right', 'right']}
        rows={[...data.year_month].reverse().map((c) => [`${MONTHS[c.month - 1]} ${c.year}`, formatPrice(c.mean), c.index ?? '—', c.n_obs])} />}
      footnote="Numbers: average price per kg in that month. Darker blue: dearer than that year's average; grey: cheaper. Blank: AMIS published no price that month. 2008–2018 is one price a week (Wednesdays)."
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
        rows={[...by].reverse().map((y) => [y.year, y.volatility_pct == null ? '—' : `${y.volatility_pct.toFixed(1)} %`, y.n_moves])} />}
      footnote={`Standard deviation of week-to-week changes of the weekly average; a year needs 26 weeks with a price the week before. Dark bar: the latest year (may be partial). Higher = riskier to hold stock.`}
    />
  )
}
