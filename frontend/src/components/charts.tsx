import {
  Area, Bar, BarChart, CartesianGrid, Cell, ComposedChart, ErrorBar, Legend, Line, LineChart, ReferenceLine, ResponsiveContainer, Tooltip, XAxis, YAxis,
} from 'recharts'
import type { ForecastBlock } from '../api/types'
import { axis, C, legend, tip } from '../lib/chartTheme'
import { formatDate, formatDecimal, formatForecast, formatForecastRange, formatMonth, formatPercent, formatPrice, formatShortDate } from '../lib/format'

const priceTick = (v: number) => `${Math.round(v)}`

type Pt = { x: string; [k: string]: string | number | number[] | null | undefined }

export function ChartBox({ children, height = 280, label }: { children: React.ReactElement; height?: number; label: string }) {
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
        <YAxis tickFormatter={priceTick} width={44} {...axis} label={{ value: unitLabel, angle: -90, position: 'insideLeft', fill: C.muted, fontSize: 12, dy: 20 }} />
        <Tooltip {...tip} formatter={(v) => [formatPrice(Number(v)), 'Price']} labelFormatter={(l) => formatDate(String(l))} />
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
    if (origin && origin.actual != null) {
      origin.forecast = origin.actual as number      // dashed line starts at the last actual
      if (forecast.points.some((p) => p.lower != null)) origin.range = [origin.actual as number, origin.actual as number]
    }
    for (const p of forecast.points) {
      const range = p.lower != null && p.upper != null ? [p.lower, p.upper] : undefined
      rows.set(p.target_week, { ...(rows.get(p.target_week) ?? { x: p.target_week }), forecast: p.yhat, ...(range ? { range } : {}) })
    }
  }
  const data = [...rows.values()].sort((a, b) => a.x.localeCompare(b.x))
  return (
    <ChartBox label={label} height={300}>
      <ComposedChart data={data} margin={{ top: 8, right: 8, bottom: 0, left: 0 }}>
        <CartesianGrid stroke={C.grid} vertical={false} />
        <XAxis dataKey="x" tickFormatter={formatShortDate} minTickGap={28} {...axis} />
        <YAxis tickFormatter={priceTick} width={44} domain={['auto', 'auto']} {...axis} />
        <Tooltip {...tip} formatter={(v, n) => (Array.isArray(v)
          ? [formatForecastRange(Number(v[0]), Number(v[1])), 'Range (80 %)']
          : [n === 'actual' ? formatPrice(Number(v)) : formatForecast(Number(v)), n === 'actual' ? 'Actual (weekly mean)' : 'Forecast'])} labelFormatter={(l) => `Week ending ${formatDate(String(l))}`} />
        <Legend {...legend} formatter={(v) => (v === 'actual' ? 'Actual (AMIS, weekly mean)' : v === 'range' ? 'Likely range (80 %)' : 'Forecast')} />
        <Area type="linear" dataKey="range" stroke="none" fill={C.forecast} fillOpacity={0.14} connectNulls isAnimationActive={false} legendType="square" />
        {forecast && <ReferenceLine x={forecast.origin_week} stroke={C.muted} strokeDasharray="2 4" label={{ value: 'Last actual week', fill: C.muted, fontSize: 11, position: 'insideTopRight' }} />}
        <Line type="linear" dataKey="actual" stroke={C.primary} strokeWidth={2} dot={false} connectNulls={false} isAnimationActive={false} />
        <Line type="linear" dataKey="forecast" stroke={C.forecast} strokeWidth={2.25} strokeDasharray="6 4" dot={{ r: 3.5, fill: '#fff', strokeWidth: 2 }} connectNulls isAnimationActive={false} />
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
        <Tooltip {...tip} formatter={(v) => [formatDecimal(Number(v) + 100, 1), 'Index (100 = yearly average)']} />
        <Bar dataKey="diff" radius={2} isAnimationActive={false}>
          {data.map((d) => <Cell key={d.x} fill={(d.diff ?? 0) >= 0 ? C.primary : C.below} />)}
          <ErrorBar dataKey="range" direction="y" width={4} stroke={C.muted} strokeWidth={1.25} />
        </Bar>
      </BarChart>
    </ChartBox>
  )
}

/** Week-to-week price swings per year; the last 52 weeks drawn darker. Years with too few weeks are left out. */
export function VolatilityChart({ years, label }: { years: Array<{ year: number; volatility_pct: number | null }>; label: string }) {
  const data = years.filter((y) => y.volatility_pct != null).map((y) => ({ x: String(y.year), v: y.volatility_pct }))
  const last = data.length ? data[data.length - 1].x : ''
  return (
    <ChartBox label={label} height={220}>
      <BarChart data={data} margin={{ top: 8, right: 8, bottom: 0, left: 0 }}>
        <CartesianGrid stroke={C.grid} vertical={false} />
        <XAxis dataKey="x" minTickGap={8} {...axis} />
        <YAxis width={40} tickFormatter={(v: number) => `${Math.round(v)}%`} {...axis} />
        <Tooltip {...tip} cursor={{ fill: 'rgb(20 32 48 / 0.04)' }} formatter={(v) => [formatPercent(Number(v)), 'Typical weekly move']} />
        <Bar dataKey="v" radius={2} isAnimationActive={false}>
          {data.map((d) => <Cell key={d.x} fill={d.x === last ? C.primaryDeep : C.below} />)}
        </Bar>
      </BarChart>
    </ChartBox>
  )
}

type SeriesDef = { key: string; name: string; color?: string; width?: number }

/** Several series on one weekly/monthly axis. Every line is solid: a dashed line means "forecast" everywhere in Zariya. */
export function MultiLineChart({ data, series, label, longRange = false }: { data: Pt[]; series: SeriesDef[]; label: string; longRange?: boolean }) {
  return (
    <ChartBox label={label} height={300}>
      <LineChart data={data} margin={{ top: 8, right: 8, bottom: 0, left: 0 }}>
        <CartesianGrid stroke={C.grid} vertical={false} />
        <XAxis dataKey="x" tickFormatter={longRange ? formatMonth : formatShortDate} minTickGap={longRange ? 40 : 28} {...axis} />
        <YAxis tickFormatter={priceTick} width={44} {...axis} />
        <Tooltip {...tip} formatter={(v, n) => [formatPrice(Number(v)), series.find((s) => s.key === n)?.name ?? String(n)]} labelFormatter={(l) => formatDate(String(l))} />
        <Legend {...legend} verticalAlign="top" align="right" height={28} formatter={(v) => series.find((s) => s.key === v)?.name ?? v} />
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
        <Tooltip {...tip} labelFormatter={(l) => `Week ending ${formatDate(String(l))}`} />
        <Legend {...legend} formatter={(v) => ({ temp_mean_c: 'Mean temperature', temp_normal_c: 'Normal for the week', precip_mm: 'Rainfall' } as Record<string, string>)[v] ?? v} />
        <Bar yAxisId="p" dataKey="precip_mm" fill="#b9cde8" isAnimationActive={false} />
        <Line yAxisId="t" dataKey="temp_mean_c" stroke={C.primary} strokeWidth={2} dot={false} isAnimationActive={false} />
        <Line yAxisId="t" dataKey="temp_normal_c" stroke={C.muted} strokeDasharray="4 4" dot={false} isAnimationActive={false} />
      </ComposedChart>
    </ChartBox>
  )
}
