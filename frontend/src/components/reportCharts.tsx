import type { ReactNode } from 'react'
import {
  Area, AreaChart, Bar, BarChart, CartesianGrid, Cell, ComposedChart, LabelList, Legend, Line, LineChart, ReferenceLine, Scatter, ScatterChart, Tooltip, XAxis, YAxis, ZAxis,
} from 'recharts'
import { formatDate, formatPercent, formatPrice, formatPriceChange, formatSignedPct } from '../lib/format'
import { axis, C, legend, tip } from '../lib/chartTheme'
import { monthTickLabel, monthTicks, niceAxis } from '../lib/chartAxis'
import { darkText, heat, pct } from '../lib/reportFormat'
import { ChartBox } from './charts'
import { ScrollX, stickyCol } from './ui'

// Report charts (farmers / investors). Same palette rules as charts.tsx: no amber (= forecast), no green/red
// (= status); blue = above / gain, slate = below / loss, so no chart hints at a meaning it does not carry.

/** The key to a heat grid: the grey steps (below) and the blue steps (above), each end named in words. */
export function HeatLegend({ below, above }: { below: string; above: string }) {
  const down = [4, 3, 2, 1].map((n) => `var(--color-heat-down-${n})`)
  const up = [1, 2, 3, 4, 5].map((n) => `var(--color-heat-up-${n})`)
  return (
    <div className="mb-3 flex flex-wrap items-center gap-x-2 gap-y-1 text-label text-muted lg:text-label-lg">
      <span>{below}</span>
      <span aria-hidden className="flex overflow-hidden rounded-[3px] border border-border">
        {[...down, ...up].map((c, i) => <span key={i} className="h-3 w-4" style={{ background: c }} />)}
      </span>
      <span>{above}</span>
    </div>
  )
}

/** A labelled grid of coloured cells (rows x columns), with a value written in every cell. Scrolls sideways on phones. */
export function HeatGrid({ label, cols, rows, scale, format, minWidth = '36rem', rowHead }: {
  label: string; cols: string[]; rows: Array<{ key: string; head: ReactNode; cells: Array<{ v: number | null; title: string; text?: string }> }>
  scale: number; format: (v: number) => string; minWidth?: string; rowHead?: string
}) {
  return (
    <ScrollX>
      <table className="w-full border-separate border-spacing-[2px] text-[0.8125rem] lg:text-[0.75rem]" style={{ minWidth }} aria-label={label}>
        <thead>
          <tr>
            <th scope="col" className={`pb-1 pr-2 text-left font-medium text-muted ${stickyCol}`}>{rowHead ?? ''}</th>
            {cols.map((c) => <th key={c} scope="col" className="pb-1 font-medium text-muted">{c}</th>)}
          </tr>
        </thead>
        <tbody>
          {rows.map((r) => (
            <tr key={r.key}>
              <th scope="row" className={`whitespace-nowrap pr-2 text-left font-medium ${stickyCol}`}>{r.head}</th>
              {r.cells.map((c, i) => (
                <td key={i} title={c.title} style={{ background: heat(c.v, scale) }}
                  className={`num h-7 min-w-[2.4rem] rounded-[3px] px-1 text-center ${darkText(c.v, scale) ? 'text-white' : 'text-text'}`}>
                  {c.text ?? (c.v == null ? '' : format(c.v))}
                </td>
              ))}
            </tr>
          ))}
        </tbody>
      </table>
    </ScrollX>
  )
}

// a category is told apart by shape as well as colour (four colours at most, then shapes carry it)
const SHAPES = ['circle', 'square', 'diamond', 'triangle'] as const

/** Growth (y) against weekly price swings (x): one dot per commodity, labelled. Top-left = grew steadily. */
export function GrowthRiskChart({ points, label }: { points: Array<{ name: string; x: number; y: number; group: string }>; label: string }) {
  // Label the 8 points farthest from the origin (the ones that stand out); the rest show their name on hover or tap.
  const named = new Set([...points].sort((a, b) => Math.hypot(b.x, b.y) - Math.hypot(a.x, a.y)).slice(0, 8).map((p) => p.name))
  const pts = points.map((p) => ({ ...p, label: named.has(p.name) ? p.name.replace(/\s*\(.*\)$/, '') : '' }))
  const groups = [...new Set(points.map((p) => p.group))]
  return (
    <ChartBox label={label} height={380}>
      <ScatterChart margin={{ top: 30, right: 24, bottom: 18, left: 0 }}>
        <CartesianGrid stroke={C.grid} />
        <XAxis type="number" dataKey="x" name="Weekly swings" unit=" %" {...axis}
          label={{ value: 'Typical weekly move, last 3 years (risk) →', position: 'insideBottom', offset: -10, fill: C.muted, fontSize: 12 }} />
        <YAxis type="number" dataKey="y" name="Growth" unit=" %" width={52} {...axis}
          label={{ value: '↑ Growth per year, last 5 years', position: 'insideTopLeft', offset: -22, dx: 56, fill: C.muted, fontSize: 12 }} />
        <ZAxis range={[60, 60]} />
        <Legend {...legend} iconType="circle" verticalAlign="top" align="right" height={28} />
        <ReferenceLine y={0} stroke={C.axisLine} />
        <Tooltip {...tip} cursor={{ strokeDasharray: '3 3' }}
          content={({ payload }) => {
            const p = payload?.[0]?.payload as { name: string; x: number; y: number } | undefined
            if (!p) return null
            return (
              <div style={tip.contentStyle}>
                <p style={tip.labelStyle}>{p.name}</p>
                <p>Growth {pct(p.y)} a year</p>
                <p>Typical weekly move {formatPercent(p.x)}</p>
              </div>
            )
          }} />
        {groups.map((g, i) => (
          <Scatter key={g} name={g} data={pts.filter((p) => p.group === g)} fill={C.series[i % C.series.length]} isAnimationActive={false}
            shape={SHAPES[i % SHAPES.length]} legendType={SHAPES[i % SHAPES.length]}>
            <LabelList dataKey="label" position="right" style={{ fontSize: 12, fill: C.muted }} />
          </Scatter>
        ))}
      </ScatterChart>
    </ChartBox>
  )
}

/** Horizontal bars, sorted, signed % values (e.g. growth per year by commodity). */
export function RankedBars({ data, label, valueName }: { data: Array<{ name: string; v: number }>; label: string; valueName: string }) {
  return (
    <ChartBox label={label} height={Math.max(220, data.length * 28 + 40)}>
      <BarChart data={data} layout="vertical" margin={{ top: 4, right: 48, bottom: 0, left: 8 }}>
        <CartesianGrid stroke={C.grid} horizontal={false} />
        <XAxis type="number" tickFormatter={(v: number) => `${v}%`} {...axis} />
        <YAxis type="category" dataKey="name" width={170} interval={0} {...axis} tick={{ fill: '#142030', fontSize: 12 }} />
        <ReferenceLine x={0} stroke={C.muted} />
        <Tooltip {...tip} cursor={{ fill: 'rgb(20 32 48 / 0.04)' }} formatter={(v) => [pct(Number(v)), valueName]} />
        <Bar dataKey="v" radius={2} isAnimationActive={false}>
          {data.map((d) => <Cell key={d.name} fill={d.v >= 0 ? C.primary : C.below} />)}
          <LabelList dataKey="v" position="right" formatter={(v: unknown) => pct(Number(v))} style={{ fontSize: 12, fill: C.muted }} />
        </Bar>
      </BarChart>
    </ChartBox>
  )
}

/** Each year's lowest-to-highest price as a bar, with the yearly average as a line. */
export function YearlyRangeChart({ years, label }: { years: Array<{ year: number; mean: number | null; min: number | null; max: number | null }>; label: string }) {
  const data = years.map((y) => ({ x: String(y.year), range: y.min != null && y.max != null ? [y.min, y.max] : null, mean: y.mean }))
  const ya = niceAxis(years.flatMap((y) => [y.min, y.max, y.mean]), { zero: true })
  return (
    <ChartBox label={label} height={300}>
      <ComposedChart data={data} margin={{ top: 8, right: 8, bottom: 0, left: 0 }}>
        <CartesianGrid stroke={C.grid} vertical={false} />
        <XAxis dataKey="x" minTickGap={6} {...axis} />
        <YAxis width={44} domain={ya.domain} ticks={ya.ticks} tickFormatter={(v: number) => `${Math.round(v)}`} {...axis} />
        <Tooltip {...tip} cursor={{ fill: 'rgb(20 32 48 / 0.04)' }}
          formatter={(v, n) => (n === 'range' && Array.isArray(v) ? [`${formatPrice(Number(v[0]))} – ${formatPrice(Number(v[1]))}`, 'Lowest – highest'] : [formatPrice(Number(v)), 'Yearly average'])} />
        <Bar dataKey="range" fill={C.below} radius={2} isAnimationActive={false} />
        <Line dataKey="mean" stroke={C.primaryDeep} strokeWidth={2} dot={{ r: 2.5 }} isAnimationActive={false} />
      </ComposedChart>
    </ChartBox>
  )
}

/** How far the weekly price is below its highest point so far (0 = at a new high). */
export function DrawdownChart({ points, label }: { points: Array<{ week_end: string; drawdown_pct: number | null }>; label: string }) {
  const xt = monthTicks(points.map((p) => p.week_end))
  return (
    <ChartBox label={label} height={240}>
      <AreaChart data={points} margin={{ top: 8, right: 8, bottom: 0, left: 0 }}>
        <CartesianGrid stroke={C.grid} vertical={false} />
        <XAxis dataKey="week_end" ticks={xt} tickFormatter={monthTickLabel(xt)} interval={0} {...axis} />
        <YAxis width={44} domain={[-100, 0]} ticks={[-100, -75, -50, -25, 0]} tickFormatter={(v: number) => `${v}%`} {...axis} />
        <Tooltip {...tip} labelFormatter={(l) => `Week to ${formatDate(String(l))}`} formatter={(v) => [pct(Number(v)), 'Below the highest so far']} />
        <Area dataKey="drawdown_pct" stroke={C.muted} fill={C.muted} fillOpacity={0.18} strokeWidth={1.25} connectNulls={false} isAnimationActive={false} />
      </AreaChart>
    </ChartBox>
  )
}

/** Histogram of weekly % moves; the outer bars hold everything beyond the edges. */
export function MovesHistogram({ bins, label }: { bins: Array<{ from: number | null; to: number | null; count: number }>; label: string }) {
  const total = bins.reduce((a, b) => a + b.count, 0) || 1
  const data = bins.map((b) => ({
    x: b.from == null ? `< ${b.to}%` : b.to == null ? `≥ ${b.from}%` : `${b.from}…${b.to}`,
    share: (b.count / total) * 100, mid: b.from == null ? -1 : b.to == null ? 1 : (b.from + b.to) / 2,
  }))
  return (
    <ChartBox label={label} height={240}>
      <BarChart data={data} margin={{ top: 8, right: 8, bottom: 0, left: 0 }}>
        <CartesianGrid stroke={C.grid} vertical={false} />
        <XAxis dataKey="x" interval={0} angle={-35} textAnchor="end" height={48} {...axis} tick={{ fill: C.muted, fontSize: 12 }} />
        <YAxis width={40} {...niceAxis(data.map((d) => d.share), { zero: true })} tickFormatter={(v: number) => `${Math.round(v)}%`} {...axis} />
        <Tooltip {...tip} cursor={{ fill: 'rgb(20 32 48 / 0.04)' }} labelFormatter={(l) => `Weekly move ${l}`} formatter={(v) => [`${formatPercent(Number(v))} of weeks`, 'Share']} />
        <Bar dataKey="share" radius={2} isAnimationActive={false}>
          {data.map((d) => <Cell key={d.x} fill={d.mid >= 0 ? C.primary : C.below} />)}
        </Bar>
      </BarChart>
    </ChartBox>
  )
}

/** One percentage line over time (monthly). Solid: dashed lines mean "forecast" in Zariya. */
export function PctLineChart({ data, label, name }: { data: Array<{ x: string; v: number | null }>; label: string; name: string }) {
  const xt = monthTicks(data.map((d) => d.x))
  return (
    <ChartBox label={label} height={220}>
      <LineChart data={data} margin={{ top: 8, right: 8, bottom: 0, left: 0 }}>
        <CartesianGrid stroke={C.grid} vertical={false} />
        <XAxis dataKey="x" ticks={xt} tickFormatter={monthTickLabel(xt)} interval={0} {...axis} />
        <YAxis width={40} {...niceAxis(data.map((d) => d.v))} tickFormatter={(v: number) => `${Math.round(v)}%`} {...axis} />
        <Tooltip {...tip} labelFormatter={(l) => formatDate(String(l))} formatter={(v) => [formatSignedPct(Number(v)), name]} />
        <Line dataKey="v" stroke={C.primary} strokeWidth={2} dot={false} connectNulls={false} isAnimationActive={false} />
      </LineChart>
    </ChartBox>
  )
}


/** A signed Rs/kg line around zero (e.g. the seasonal part or the rest of an STL split). Solid: never a forecast. */
export function SignedLineChart({ data, label, name, height = 180 }: { data: Array<{ x: string; v: number | null }>; label: string; name: string; height?: number }) {
  const xt = monthTicks(data.map((d) => d.x), 4)
  return (
    <ChartBox label={label} height={height}>
      <LineChart data={data} margin={{ top: 8, right: 8, bottom: 0, left: 0 }}>
        <CartesianGrid stroke={C.grid} vertical={false} />
        <XAxis dataKey="x" ticks={xt} tickFormatter={monthTickLabel(xt)} interval={0} {...axis} />
        <YAxis width={44} {...niceAxis(data.map((d) => d.v).concat(0))} tickFormatter={(v: number) => `${v > 0 ? '+' : ''}${Math.round(v)}`} {...axis} />
        <ReferenceLine y={0} stroke={C.axisLine} />
        <Tooltip {...tip} labelFormatter={(l) => `Week to ${formatDate(String(l))}`}
          formatter={(v) => [formatPriceChange(Number(v)), name]} />
        <Line dataKey="v" stroke={C.primaryDeep} strokeWidth={1.75} dot={false} connectNulls={false} isAnimationActive={false} />
      </LineChart>
    </ChartBox>
  )
}
