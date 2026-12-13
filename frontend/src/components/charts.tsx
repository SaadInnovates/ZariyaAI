import { useState, type ReactElement } from 'react'
import {
  Area, Bar, BarChart, CartesianGrid, Cell, ComposedChart, ErrorBar, Line, LineChart, ReferenceLine, ResponsiveContainer, Tooltip, XAxis, YAxis,
} from 'recharts'
import type { ForecastBlock } from '../api/types'
import { endLabelOffsets, monthTickLabel, monthTicks, niceAxis } from '../lib/chartAxis'
import { axis, C, tip } from '../lib/chartTheme'
import { formatDate, formatDecimal, formatForecast, formatForecastRange, formatPercent, formatPrice } from '../lib/format'
import { usePhone } from '../lib/useMedia'

// Chart rules (DESIGN.md, redesign phase 4): observed = solid 2 px; forecast = dashed (6 4) 2 px without markers;
// at most four coloured series (series-1..4); round value ticks and month-aligned date ticks; gridlines in the border
// colour; the unit goes in the chart title, never in a rotated axis title; the legend sits top left, under the title.

const priceTick = (v: number) => `${Math.round(v)}`

type Pt = { x: string; [k: string]: string | number | number[] | null | undefined }

export function ChartBox({ children, height = 280, label }: { children: ReactElement; height?: number; label: string }) {
  return (
    <div role="img" aria-label={label} style={{ width: '100%', height }}>
      <ResponsiveContainer width="100%" height="100%">{children}</ResponsiveContainer>
    </div>
  )
}

export type LegendItem = { label: string; color: string; mark: 'line' | 'dashed' | 'band' | 'bar' | 'thin' }

/** The legend, top left under the chart title. Each swatch draws the mark it stands for (a band is a filled
 *  rectangle, bars a square, a dashed line dashed), so the key never contradicts the chart. */
export function ChartLegend({ items }: { items: LegendItem[] }) {
  return (
    <ul className="mb-3 flex flex-wrap gap-x-4 gap-y-1 text-label text-muted lg:text-[0.8125rem]">
      {items.map((it) => (
        <li key={it.label} className="flex items-center gap-1.5">
          <svg aria-hidden width="18" height="10" viewBox="0 0 18 10" className="shrink-0">
            {it.mark === 'band' ? <rect x="0" y="1" width="18" height="8" rx="1.5" fill={it.color} fillOpacity="0.22" />
              : it.mark === 'bar' ? <rect x="4" y="0" width="10" height="10" rx="1.5" fill={it.color} />
              : <line x1="0" x2="18" y1="5" y2="5" stroke={it.color} strokeWidth={it.mark === 'thin' ? 1.5 : 2.25} strokeDasharray={it.mark === 'dashed' ? '6 4' : undefined} />}
          </svg>
          {it.label}
        </li>
      ))}
    </ul>
  )
}

/** Date axis props: ticks on the first point of a month, labelled "Mar" or "Jan 2026". */
function dateAxis(xs: string[], max = 6) {
  const ticks = monthTicks(xs, max)
  return { ticks, tickFormatter: monthTickLabel(ticks), interval: 0 as const }
}

/** Observed prices; gaps stay gaps (never interpolated). The unit belongs in the chart title. */
export function PriceChart({ data, label }: { data: Array<{ x: string; price: number | null }>; label: string }) {
  const phone = usePhone()
  const y = niceAxis(data.map((d) => d.price))
  return (
    <ChartBox label={label}>
      <LineChart data={data} margin={{ top: 8, right: 8, bottom: 0, left: 0 }}>
        <CartesianGrid stroke={C.grid} vertical={false} />
        <XAxis dataKey="x" {...dateAxis(data.map((d) => d.x), phone ? 4 : 6)} {...axis} />
        <YAxis tickFormatter={priceTick} width={40} domain={y.domain} ticks={y.ticks} {...axis} />
        <Tooltip {...tip} formatter={(v) => [formatPrice(Number(v)), 'Price']} labelFormatter={(l) => formatDate(String(l))} />
        <Line type="linear" dataKey="price" stroke={C.primary} strokeWidth={2} dot={false} connectNulls={false} isAnimationActive={false} />
      </LineChart>
    </ChartBox>
  )
}

const PHONE_WEEKS = 12

/** Weekly observed (solid blue) vs forecast (dashed amber): never confusable, also by line style. On phones the
 *  chart opens on the last 12 weeks plus the forecast, with a button for the whole history. */
export function ForecastChart({ actual, forecast, label }: { actual: Array<{ week_end: string; price: number | null }>; forecast: ForecastBlock | null; label: string }) {
  const phone = usePhone()
  const [all, setAll] = useState(false)
  const recent = phone && !all && actual.length > PHONE_WEEKS
  const shown = recent ? [...actual].sort((a, b) => a.week_end.localeCompare(b.week_end)).slice(-PHONE_WEEKS) : actual

  const rows = new Map<string, Pt>()
  for (const a of shown) rows.set(a.week_end, { x: a.week_end, actual: a.price })
  const hasRange = !!forecast?.points.some((p) => p.lower != null)
  if (forecast) {
    const origin = rows.get(forecast.origin_week)
    if (origin && origin.actual != null) {
      origin.forecast = origin.actual as number      // the dashed line starts at the last observed week
      if (hasRange) origin.range = [origin.actual as number, origin.actual as number]
    }
    for (const p of forecast.points) {
      const range = p.lower != null && p.upper != null ? [p.lower, p.upper] : undefined
      rows.set(p.target_week, { ...(rows.get(p.target_week) ?? { x: p.target_week }), forecast: p.yhat, ...(range ? { range } : {}) })
    }
  }
  const data = [...rows.values()].sort((a, b) => a.x.localeCompare(b.x))
  const y = niceAxis(data.flatMap((d) => [d.actual as number | null, d.forecast as number | null, ...((d.range as number[] | undefined) ?? [])]))
  const legendItems: LegendItem[] = [
    { label: 'Observed (AMIS, weekly mean)', color: C.primary, mark: 'line' },
    ...(forecast ? [{ label: 'Forecast', color: C.forecast, mark: 'dashed' as const }] : []),
    ...(hasRange ? [{ label: 'Likely range (80 %)', color: C.forecast, mark: 'band' as const }] : []),
  ]
  return (
    <div>
      <ChartLegend items={legendItems} />
      <ChartBox label={label} height={300}>
        <ComposedChart data={data} margin={{ top: 18, right: 8, bottom: 0, left: 0 }}>
          <CartesianGrid stroke={C.grid} vertical={false} />
          <XAxis dataKey="x" {...dateAxis(data.map((d) => d.x), phone ? 4 : 6)} {...axis} />
          <YAxis tickFormatter={priceTick} width={40} domain={y.domain} ticks={y.ticks} {...axis} />
          <Tooltip {...tip} formatter={(v, n) => (Array.isArray(v)
            ? [formatForecastRange(Number(v[0]), Number(v[1])), 'Range (80 %)']
            : [n === 'actual' ? formatPrice(Number(v)) : formatForecast(Number(v)), n === 'actual' ? 'Observed (weekly mean)' : 'Forecast'])} labelFormatter={(l) => `Week ending ${formatDate(String(l))}`} />
          <Area type="linear" dataKey="range" stroke="none" fill={C.forecast} fillOpacity={0.14} connectNulls isAnimationActive={false} />
          {forecast && <ReferenceLine x={forecast.origin_week} stroke={C.muted} strokeDasharray="2 4" label={{ value: 'Last observed week', fill: C.muted, fontSize: 12, position: 'insideTopRight', dy: -16 }} />}
          <Line type="linear" dataKey="actual" stroke={C.primary} strokeWidth={2} dot={false} connectNulls={false} isAnimationActive={false} />
          <Line type="linear" dataKey="forecast" stroke={C.forecast} strokeWidth={2} strokeDasharray="6 4" dot={false} activeDot={{ r: 3.5 }} connectNulls isAnimationActive={false} />
        </ComposedChart>
      </ChartBox>
      {phone && actual.length > PHONE_WEEKS && (
        <button type="button" onClick={() => setAll((v) => !v)} className="btn btn-secondary btn-sm mt-3">
          {all ? `Show the last ${PHONE_WEEKS} weeks` : `Show all ${actual.length} weeks`}
        </button>
      )}
    </div>
  )
}

/** Monthly seasonal index (100 = that year's average), drawn up or down from the 100 line, with the min-max range
 *  over the years as whiskers. Above-average months in blue, below-average in grey-blue. */
export function SeasonalityChart({ months, label }: { months: Array<{ month: number; index_mean: number | null; index_min: number | null; index_max: number | null }>; label: string }) {
  const names = ['Jan', 'Feb', 'Mar', 'Apr', 'May', 'Jun', 'Jul', 'Aug', 'Sep', 'Oct', 'Nov', 'Dec']
  const data = months.map((m) => ({
    x: names[m.month - 1], diff: m.index_mean == null ? null : m.index_mean - 100,
    range: m.index_mean != null && m.index_min != null && m.index_max != null ? [m.index_mean - m.index_min, m.index_max - m.index_mean] : [0, 0],
  }))
  // the axis must hold the whiskers too, or they are cut off at the plot edge
  const y = niceAxis(months.flatMap((m) => [m.index_mean, m.index_min, m.index_max].map((v) => (v == null ? null : v - 100))).concat(0))
  return (
    <div>
      <ChartLegend items={[
        { label: 'Dearer than the yearly average', color: C.primary, mark: 'bar' },
        { label: 'Cheaper', color: C.below, mark: 'bar' },
        { label: 'Range over the years', color: C.muted, mark: 'thin' },
      ]} />
      <ChartBox label={label} height={260}>
        <BarChart data={data} margin={{ top: 8, right: 8, bottom: 0, left: 0 }}>
          <CartesianGrid stroke={C.grid} vertical={false} />
          <XAxis dataKey="x" interval={0} {...axis} />
          <YAxis width={40} domain={y.domain} ticks={y.ticks} tickFormatter={(v: number) => `${Math.round(v + 100)}`} {...axis} />
          <ReferenceLine y={0} stroke={C.muted} strokeDasharray="2 3" />
          <Tooltip {...tip} formatter={(v) => [formatDecimal(Number(v) + 100, 1), 'Index (100 = yearly average)']} />
          <Bar dataKey="diff" radius={2} isAnimationActive={false}>
            {data.map((d) => <Cell key={d.x} fill={(d.diff ?? 0) >= 0 ? C.primary : C.below} />)}
            <ErrorBar dataKey="range" direction="y" width={4} stroke={C.muted} strokeWidth={1.25} />
          </Bar>
        </BarChart>
      </ChartBox>
    </div>
  )
}

/** Week-to-week price swings per year; the latest year drawn darker. Years with too few weeks are left out. */
export function VolatilityChart({ years, label }: { years: Array<{ year: number; volatility_pct: number | null }>; label: string }) {
  const data = years.filter((y) => y.volatility_pct != null).map((y) => ({ x: String(y.year), v: y.volatility_pct }))
  const last = data.length ? data[data.length - 1].x : ''
  const y = niceAxis(data.map((d) => d.v), { zero: true })
  return (
    <ChartBox label={label} height={220}>
      <BarChart data={data} margin={{ top: 8, right: 8, bottom: 0, left: 0 }}>
        <CartesianGrid stroke={C.grid} vertical={false} />
        <XAxis dataKey="x" minTickGap={8} {...axis} />
        <YAxis width={40} domain={y.domain} ticks={y.ticks} tickFormatter={(v: number) => `${Math.round(v)}%`} {...axis} />
        <Tooltip {...tip} cursor={{ fill: 'rgb(20 32 48 / 0.04)' }} formatter={(v) => [formatPercent(Number(v)), 'Typical weekly move']} />
        <Bar dataKey="v" radius={2} isAnimationActive={false}>
          {data.map((d) => <Cell key={d.x} fill={d.x === last ? C.primaryDeep : C.below} />)}
        </Bar>
      </BarChart>
    </ChartBox>
  )
}

type SeriesDef = { key: string; name: string; color?: string; width?: number }

const HEIGHT = 300, PLOT_H = HEIGHT - 8 - 30   // chart height minus the top margin and the x axis

/** Several series on one weekly/monthly axis. Every line is solid: a dashed line means "forecast" everywhere in Zariya.
 *  `endLabels`: each line is named at its right end (wide screens; nudged apart so names never overlap). */
export function MultiLineChart({ data, series, label, endLabels = false }: { data: Pt[]; series: SeriesDef[]; label: string; endLabels?: boolean }) {
  const phone = usePhone()
  const color = (s: SeriesDef, i: number) => s.color ?? C.series[Math.min(i, C.series.length - 1)]
  const y = niceAxis(data.flatMap((d) => series.map((s) => d[s.key] as number | null)))
  const direct = endLabels && !phone && series.length > 1
  const lastIdx: Record<string, number> = {}
  const lastVal: Record<string, number | null> = {}
  for (const s of series) {
    let i = data.length - 1
    while (i >= 0 && data[i][s.key] == null) i--
    lastIdx[s.key] = i
    lastVal[s.key] = i >= 0 ? (data[i][s.key] as number) : null
  }
  const dy = direct ? endLabelOffsets(lastVal, y.domain, PLOT_H) : {}
  const right = direct ? Math.min(120, 12 + 7 * Math.max(...series.map((s) => s.name.length))) : 8
  return (
    <div>
      <ChartLegend items={series.map((s, i) => ({ label: s.name, color: color(s, i), mark: (s.width ?? 2) < 2 ? 'thin' as const : 'line' as const }))} />
      <ChartBox label={label} height={HEIGHT}>
        <LineChart data={data} margin={{ top: 8, right, bottom: 0, left: 0 }}>
          <CartesianGrid stroke={C.grid} vertical={false} />
          <XAxis dataKey="x" {...dateAxis(data.map((d) => d.x), phone ? 4 : 6)} {...axis} />
          <YAxis tickFormatter={priceTick} width={40} domain={y.domain} ticks={y.ticks} {...axis} />
          <Tooltip {...tip} formatter={(v, n) => [formatPrice(Number(v)), series.find((s) => s.key === n)?.name ?? String(n)]} labelFormatter={(l) => formatDate(String(l))} />
          {series.map((s, i) => (
            <Line key={s.key} type="linear" dataKey={s.key} stroke={color(s, i)} strokeWidth={s.width ?? 2} dot={false}
              connectNulls={false} isAnimationActive={false}
              label={direct ? (p: { index?: number; x?: number | string; y?: number | string }) => (p.index === lastIdx[s.key]
                ? <text x={Number(p.x) + 6} y={Number(p.y) + (dy[s.key] ?? 0)} dy={4} fill={color(s, i)} fontSize={12} fontWeight={600}>{s.name}</text>
                : <g />) : undefined} />
          ))}
        </LineChart>
      </ChartBox>
    </div>
  )
}

/** Weekly temperature against its normal, and rainfall (Open-Meteo), as two small charts on one shared week axis
 *  (no dual axis: each chart has one unit). The normal is a solid thin grey line: a dashed line would read as a forecast. */
export function WeatherChart({ weekly, label }: { weekly: Array<{ week_end: string; temp_mean_c: number | null; temp_normal_c: number | null; precip_mm: number | null }>; label: string }) {
  const phone = usePhone()
  const data = weekly.map((w) => ({ x: w.week_end, ...w }))
  const x = dateAxis(data.map((d) => d.x), phone ? 4 : 6)
  const t = niceAxis(weekly.flatMap((w) => [w.temp_mean_c, w.temp_normal_c]))
  const p = niceAxis(weekly.map((w) => w.precip_mm), { zero: true, target: 2 })
  const margin = { top: 6, right: 8, bottom: 0, left: 0 }
  const when = (l: unknown) => `Week ending ${formatDate(String(l))}`
  return (
    <div>
      <ChartLegend items={[
        { label: 'Mean temperature', color: C.primary, mark: 'line' },
        { label: 'Normal for the week', color: C.series[3], mark: 'thin' },
        { label: 'Rainfall', color: C.below, mark: 'bar' },
      ]} />
      <p className="text-label font-medium text-muted lg:text-label-lg">Temperature (°C)</p>
      <ChartBox label={`${label}: temperature`} height={170}>
        <LineChart data={data} margin={margin} syncId="weather">
          <CartesianGrid stroke={C.grid} vertical={false} />
          <XAxis dataKey="x" {...x} {...axis} tick={false} height={4} />
          <YAxis width={40} domain={t.domain} ticks={t.ticks} {...axis} />
          <Tooltip {...tip} labelFormatter={when}
            formatter={(v, n) => [`${formatDecimal(Number(v), 1)} °C`, n === 'temp_normal_c' ? 'Normal for the week' : 'Mean temperature']} />
          <Line dataKey="temp_normal_c" stroke={C.series[3]} strokeWidth={1.5} dot={false} isAnimationActive={false} />
          <Line dataKey="temp_mean_c" stroke={C.primary} strokeWidth={2} dot={false} isAnimationActive={false} />
        </LineChart>
      </ChartBox>
      <p className="mt-2 text-label font-medium text-muted lg:text-label-lg">Rainfall (mm per week)</p>
      <ChartBox label={`${label}: rainfall`} height={120}>
        <BarChart data={data} margin={margin} syncId="weather">
          <CartesianGrid stroke={C.grid} vertical={false} />
          <XAxis dataKey="x" {...x} {...axis} />
          <YAxis width={40} domain={p.domain} ticks={p.ticks} {...axis} />
          <Tooltip {...tip} cursor={{ fill: 'rgb(20 32 48 / 0.04)' }} labelFormatter={when} formatter={(v) => [`${formatDecimal(Number(v), 1)} mm`, 'Rainfall']} />
          <Bar dataKey="precip_mm" fill={C.below} isAnimationActive={false} />
        </BarChart>
      </ChartBox>
    </div>
  )
}
