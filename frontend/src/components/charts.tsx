import {
  Bar, BarChart, CartesianGrid, Cell, ComposedChart, ErrorBar, Legend, Line, LineChart, ReferenceLine, ResponsiveContainer, Tooltip, XAxis, YAxis,
} from 'recharts'
import type { ForecastBlock } from '../api/types'
import { formatDate, formatPrice, formatShortDate } from '../lib/format'

// Series colours avoid amber (= forecast) and green/red (= status): a line's colour never suggests a meaning it lacks.
const C = {
  primary: '#1d5fae', primaryDeep: '#0f3a6b', forecast: '#b7791f', grid: '#e3e7ec', muted: '#5b6673', below: '#b8c4d3',
  series: ['#1d5fae', '#475569', '#2c7a8a', '#7a3fae', '#9c4f6e', '#6b8fb8'],
}
const axis = { stroke: C.muted, fontSize: 12, tickLine: false }
const priceTick = (v: number) => `${Math.round(v)}`

type Pt = { x: string; [k: string]: string | number | null | undefined }

function ChartBox({ children, height = 280, label }: { children: React.ReactElement; height?: number; label: string }) {
  return (
    <div role="img" aria-label={label} style={{ width: '100%', height }}>
      <ResponsiveContainer width="100%" height="100%">{children}</ResponsiveContainer>
    </div>
  )
}

/** Observed prices; gaps stay gaps (never interpolated). */
export function PriceChart({ data, label, unitLabel = 'Rs/kg' }: { data: Array<{ x: string; price: number | null }>; label: string; unitLabel?: string }) {
  return (
    <ChartBox label={label}>
      <LineChart data={data} margin={{ top: 8, right: 8, bottom: 0, left: 0 }}>
        <CartesianGrid stroke={C.grid} vertical={false} />
        <XAxis dataKey="x" tickFormatter={formatShortDate} minTickGap={28} {...axis} />
        <YAxis tickFormatter={priceTick} width={44} {...axis} label={{ value: unitLabel, angle: -90, position: 'insideLeft', fill: C.muted, fontSize: 12 }} />
        <Tooltip formatter={(v) => [formatPrice(Number(v)), 'Price']} labelFormatter={(l) => formatDate(String(l))} />
        <Line type="linear" dataKey="price" stroke={C.primary} strokeWidth={2} dot={false} connectNulls={false} isAnimationActive={false} />
      </LineChart>
    </ChartBox>
  )
}

/** Weekly actual (solid blue) vs forecast (dashed amber) — never confusable, also by line style. */
export function ForecastChart({ actual, forecast, label }: { actual: Array<{ week_end: string; price: number | null }>; forecast: ForecastBlock | null; label: string }) {
  const rows = new Map<string, Pt>()
  for (const a of actual) rows.set(a.week_end, { x: a.week_end, actual: a.price })
  if (forecast) {
    const origin = rows.get(forecast.origin_week)
    if (origin && origin.actual != null) origin.forecast = origin.actual as number      // dashed line starts at the last actual
    for (const p of forecast.points) rows.set(p.target_week, { ...(rows.get(p.target_week) ?? { x: p.target_week }), forecast: p.yhat })
  }
  const data = [...rows.values()].sort((a, b) => a.x.localeCompare(b.x))
  return (
    <ChartBox label={label} height={300}>
      <ComposedChart data={data} margin={{ top: 8, right: 8, bottom: 0, left: 0 }}>
        <CartesianGrid stroke={C.grid} vertical={false} />
        <XAxis dataKey="x" tickFormatter={formatShortDate} minTickGap={28} {...axis} />
        <YAxis tickFormatter={priceTick} width={44} domain={['auto', 'auto']} {...axis} />
        <Tooltip formatter={(v, n) => [formatPrice(Number(v)), n === 'actual' ? 'Actual (weekly mean)' : 'Forecast']} labelFormatter={(l) => `Week ending ${formatDate(String(l))}`} />
        <Legend formatter={(v) => (v === 'actual' ? 'Actual (AMIS, weekly mean)' : 'Forecast')} />
        {forecast && <ReferenceLine x={forecast.origin_week} stroke={C.muted} strokeDasharray="2 4" label={{ value: 'Last actual week', fill: C.muted, fontSize: 11, position: 'insideTopRight' }} />}
        <Line type="linear" dataKey="actual" stroke={C.primary} strokeWidth={2} dot={false} connectNulls={false} isAnimationActive={false} />
        <Line type="linear" dataKey="forecast" stroke={C.forecast} strokeWidth={2} strokeDasharray="6 4" dot={{ r: 3 }} connectNulls isAnimationActive={false} />
      </ComposedChart>
    </ChartBox>
  )
}

/** Monthly seasonal index (100 = that year's average), drawn up or down from the 100 line, with the min-max range
 *  over the years. Above-average months in blue, below-average in grey-blue. */
export function SeasonalityChart({ months, label }: { months: Array<{ month: number; index_mean: number | null; index_min: number | null; index_max: number | null }>; label: string }) {
  const names = ['Jan', 'Feb', 'Mar', 'Apr', 'May', 'Jun', 'Jul', 'Aug', 'Sep', 'Oct', 'Nov', 'Dec']
  const data = months.map((m) => ({
    x: names[m.month - 1], diff: m.index_mean == null ? null : m.index_mean - 100,
    range: m.index_mean != null && m.index_min != null && m.index_max != null ? [m.index_mean - m.index_min, m.index_max - m.index_mean] : [0, 0],
  }))
  return (
    <ChartBox label={label} height={260}>
      <BarChart data={data} margin={{ top: 8, right: 8, bottom: 0, left: 0 }}>
        <CartesianGrid stroke={C.grid} vertical={false} />
        <XAxis dataKey="x" {...axis} />
        <YAxis width={40} domain={['auto', 'auto']} tickFormatter={(v: number) => `${Math.round(v + 100)}`} {...axis} />
        <ReferenceLine y={0} stroke={C.muted} strokeDasharray="4 4" />
        <Tooltip formatter={(v) => [(Number(v) + 100).toFixed(1), 'Index (100 = yearly average)']} />
        <Bar dataKey="diff" radius={2} isAnimationActive={false}>
          {data.map((d) => <Cell key={d.x} fill={(d.diff ?? 0) >= 0 ? C.primary : C.below} />)}
          <ErrorBar dataKey="range" width={4} stroke={C.muted} />
        </Bar>
      </BarChart>
    </ChartBox>
  )
}

type SeriesDef = { key: string; name: string; color?: string; width?: number }

/** Several series on one weekly/monthly axis. Every line is solid: a dashed line means "forecast" everywhere in Zariya. */
export function MultiLineChart({ data, series, label }: { data: Pt[]; series: SeriesDef[]; label: string }) {
  return (
    <ChartBox label={label} height={300}>
      <LineChart data={data} margin={{ top: 8, right: 8, bottom: 0, left: 0 }}>
        <CartesianGrid stroke={C.grid} vertical={false} />
        <XAxis dataKey="x" tickFormatter={formatShortDate} minTickGap={28} {...axis} />
        <YAxis tickFormatter={priceTick} width={44} {...axis} />
        <Tooltip formatter={(v, n) => [formatPrice(Number(v)), series.find((s) => s.key === n)?.name ?? String(n)]} labelFormatter={(l) => formatDate(String(l))} />
        <Legend verticalAlign="top" align="right" height={28} formatter={(v) => series.find((s) => s.key === v)?.name ?? v} />
        {series.map((s, i) => (
          <Line key={s.key} type="linear" dataKey={s.key} stroke={s.color ?? C.series[i % C.series.length]} strokeWidth={s.width ?? 2} dot={false}
            connectNulls={false} isAnimationActive={false} />
        ))}
      </LineChart>
    </ChartBox>
  )
}

/** Weekly temperature vs its normal, and rainfall (Open-Meteo). */
export function WeatherChart({ weekly, label }: { weekly: Array<{ week_end: string; temp_mean_c: number | null; temp_normal_c: number | null; precip_mm: number | null }>; label: string }) {
  return (
    <ChartBox label={label} height={240}>
      <ComposedChart data={weekly.map((w) => ({ x: w.week_end, ...w }))} margin={{ top: 8, right: 8, bottom: 0, left: 0 }}>
        <CartesianGrid stroke={C.grid} vertical={false} />
        <XAxis dataKey="x" tickFormatter={formatShortDate} minTickGap={20} {...axis} />
        <YAxis yAxisId="t" width={36} {...axis} unit="°" />
        <YAxis yAxisId="p" orientation="right" width={36} {...axis} unit="mm" />
        <Tooltip labelFormatter={(l) => `Week ending ${formatDate(String(l))}`} />
        <Legend formatter={(v) => ({ temp_mean_c: 'Mean temperature', temp_normal_c: 'Normal for the week', precip_mm: 'Rainfall' } as Record<string, string>)[v] ?? v} />
        <Bar yAxisId="p" dataKey="precip_mm" fill="#9cc0e8" isAnimationActive={false} />
        <Line yAxisId="t" dataKey="temp_mean_c" stroke={C.primary} strokeWidth={2} dot={false} isAnimationActive={false} />
        <Line yAxisId="t" dataKey="temp_normal_c" stroke={C.muted} strokeDasharray="4 4" dot={false} isAnimationActive={false} />
      </ComposedChart>
    </ChartBox>
  )
}
