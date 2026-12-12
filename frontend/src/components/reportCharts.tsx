import type { ReactNode } from 'react'
import {
  Area, AreaChart, Bar, BarChart, CartesianGrid, Cell, ComposedChart, LabelList, Legend, Line, LineChart, ReferenceLine, Scatter, ScatterChart, Tooltip, XAxis, YAxis, ZAxis,
} from 'recharts'
import { formatDate, formatMonth, formatPrice, formatShortDate } from '../lib/format'
import { axis, C, legend, tip } from '../lib/chartTheme'
import { darkText, heat, pct } from '../lib/reportFormat'
import { ChartBox } from './charts'

// Report charts (farmers / investors). Same palette rules as charts.tsx: no amber (= forecast), no green/red
// (= status); blue = above / gain, slate = below / loss, so no chart hints at a meaning it does not carry.

/** A labelled grid of coloured cells (rows x columns), with a value written in every cell. Scrolls sideways on phones. */
export function HeatGrid({ label, cols, rows, scale, format, minWidth = '36rem', rowHead }: {
  label: string; cols: string[]; rows: Array<{ key: string; head: ReactNode; cells: Array<{ v: number | null; title: string; text?: string }> }>
  scale: number; format: (v: number) => string; minWidth?: string; rowHead?: string
}) {
  return (
    <div className="overflow-x-auto">
      <table className="w-full border-separate border-spacing-[2px] text-[0.72rem]" style={{ minWidth }} aria-label={label}>
        <thead>
          <tr>
            <th scope="col" className="pb-1 pr-2 text-left font-medium text-muted">{rowHead ?? ''}</th>
            {cols.map((c) => <th key={c} scope="col" className="pb-1 font-medium text-muted">{c}</th>)}
          </tr>
        </thead>
        <tbody>
          {rows.map((r) => (
            <tr key={r.key}>
              <th scope="row" className="whitespace-nowrap pr-2 text-left font-medium">{r.head}</th>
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
    </div>
  )
}

/** Growth (y) against weekly price swings (x): one dot per commodity, labelled. Top-left = grew steadily. */
export function GrowthRiskChart({ points, label }: { points: Array<{ name: string; x: number; y: number; group: string }>; label: string }) {
  // Label only the points that stand out (highest / lowest growth, biggest swings); the rest are in the tooltip and table.
  const byY = [...points].sort((a, b) => b.y - a.y)
  const named = new Set([...byY.slice(0, 4), ...byY.slice(-3), ...[...points].sort((a, b) => b.x - a.x).slice(0, 4)].map((p) => p.name))
  const pts = points.map((p) => ({ ...p, label: named.has(p.name) ? p.name.replace(/\s*\(.*\)$/, '') : '' }))
  const groups = [...new Set(points.map((p) => p.group))]
  return (
    <ChartBox label={label} height={380}>
      <ScatterChart margin={{ top: 12, right: 24, bottom: 18, left: 0 }}>
        <CartesianGrid stroke={C.grid} />
        <XAxis type="number" dataKey="x" name="Weekly swings" unit=" %" {...axis}
          label={{ value: 'Typical weekly move, last 3 years (risk) →', position: 'insideBottom', offset: -10, fill: C.muted, fontSize: 12 }} />
        <YAxis type="number" dataKey="y" name="Growth" unit=" %" width={72} {...axis}
          label={{ value: 'Growth per year, last 5 years →', angle: -90, position: 'insideLeft', offset: 0, fill: C.muted, fontSize: 12, style: { textAnchor: 'middle' } }} />
        <ZAxis range={[60, 60]} />
        <Legend {...legend} iconType="circle" verticalAlign="top" align="right" height={28} />
        <ReferenceLine y={0} stroke={C.muted} strokeDasharray="4 4" />
        <Tooltip {...tip} cursor={{ strokeDasharray: '3 3' }}
          content={({ payload }) => {
            const p = payload?.[0]?.payload as { name: string; x: number; y: number } | undefined
            if (!p) return null
            return (
              <div style={tip.contentStyle}>
                <p style={tip.labelStyle}>{p.name}</p>
                <p>Growth {pct(p.y)} a year</p>
                <p>Typical weekly move {p.x.toFixed(1)} %</p>
              </div>
            )
          }} />
        {groups.map((g, i) => (
          <Scatter key={g} name={g} data={pts.filter((p) => p.group === g)} fill={C.series[i % C.series.length]} isAnimationActive={false}>
            <LabelList dataKey="label" position="right" style={{ fontSize: 10, fill: C.muted }} />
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
          <LabelList dataKey="v" position="right" formatter={(v: unknown) => pct(Number(v))} style={{ fontSize: 11, fill: C.muted }} />
        </Bar>
      </BarChart>
    </ChartBox>
  )
}

/** Each year's lowest-to-highest price as a bar, with the yearly average as a line. */
export function YearlyRangeChart({ years, label }: { years: Array<{ year: number; mean: number | null; min: number | null; max: number | null }>; label: string }) {
  const data = years.map((y) => ({ x: String(y.year), range: y.min != null && y.max != null ? [y.min, y.max] : null, mean: y.mean }))
  return (
    <ChartBox label={label} height={300}>
      <ComposedChart data={data} margin={{ top: 8, right: 8, bottom: 0, left: 0 }}>
        <CartesianGrid stroke={C.grid} vertical={false} />
        <XAxis dataKey="x" minTickGap={6} {...axis} />
        <YAxis width={44} tickFormatter={(v: number) => `${Math.round(v)}`} {...axis} />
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
  return (
    <ChartBox label={label} height={240}>
      <AreaChart data={points} margin={{ top: 8, right: 8, bottom: 0, left: 0 }}>
        <CartesianGrid stroke={C.grid} vertical={false} />
        <XAxis dataKey="week_end" tickFormatter={formatShortDate} minTickGap={40} {...axis} />
        <YAxis width={44} domain={[-100, 0]} tickFormatter={(v: number) => `${v}%`} {...axis} />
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
        <XAxis dataKey="x" interval={0} angle={-35} textAnchor="end" height={48} {...axis} tick={{ fill: C.muted, fontSize: 10 }} />
        <YAxis width={40} tickFormatter={(v: number) => `${Math.round(v)}%`} {...axis} />
        <Tooltip {...tip} cursor={{ fill: 'rgb(20 32 48 / 0.04)' }} labelFormatter={(l) => `Weekly move ${l}`} formatter={(v) => [`${Number(v).toFixed(1)} % of weeks`, 'Share']} />
        <Bar dataKey="share" radius={2} isAnimationActive={false}>
          {data.map((d) => <Cell key={d.x} fill={d.mid >= 0 ? C.primary : C.below} />)}
        </Bar>
      </BarChart>
    </ChartBox>
  )
}

/** One percentage line over time (monthly). Solid: dashed lines mean "forecast" in Zariya. */
export function PctLineChart({ data, label, name }: { data: Array<{ x: string; v: number | null }>; label: string; name: string }) {
  return (
    <ChartBox label={label} height={220}>
      <LineChart data={data} margin={{ top: 8, right: 8, bottom: 0, left: 0 }}>
        <CartesianGrid stroke={C.grid} vertical={false} />
        <XAxis dataKey="x" tickFormatter={formatShortDate} minTickGap={36} {...axis} />
        <YAxis width={40} tickFormatter={(v: number) => `${Math.round(v)}%`} {...axis} />
        <Tooltip {...tip} labelFormatter={(l) => formatDate(String(l))} formatter={(v) => [`${Number(v).toFixed(1)} %`, name]} />
        <Line dataKey="v" stroke={C.primary} strokeWidth={2} dot={false} connectNulls={false} isAnimationActive={false} />
      </LineChart>
    </ChartBox>
  )
}


/** A signed Rs/kg line around zero (e.g. the seasonal part or the rest of an STL split). Solid: never a forecast. */
export function SignedLineChart({ data, label, name, height = 180 }: { data: Array<{ x: string; v: number | null }>; label: string; name: string; height?: number }) {
  return (
    <ChartBox label={label} height={height}>
      <LineChart data={data} margin={{ top: 8, right: 8, bottom: 0, left: 0 }}>
        <CartesianGrid stroke={C.grid} vertical={false} />
        <XAxis dataKey="x" tickFormatter={formatMonth} minTickGap={40} {...axis} />
        <YAxis width={44} tickFormatter={(v: number) => `${v > 0 ? '+' : ''}${Math.round(v)}`} {...axis} />
        <ReferenceLine y={0} stroke={C.muted} strokeDasharray="4 4" />
        <Tooltip {...tip} labelFormatter={(l) => `Week to ${formatDate(String(l))}`}
          formatter={(v) => [`${Number(v) > 0 ? '+' : Number(v) < 0 ? '−' : ''}Rs ${Math.abs(Number(v)).toFixed(2)}`, name]} />
        <Line dataKey="v" stroke={C.primaryDeep} strokeWidth={1.75} dot={false} connectNulls={false} isAnimationActive={false} />
      </LineChart>
    </ChartBox>
  )
}
