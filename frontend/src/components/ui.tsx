import { useState, type ReactNode } from 'react'
import type { ForecastStatus, FreshnessStatus } from '../api/types'
import { formatDate, formatPct } from '../lib/format'

export function Card({ children, className = '', as: Tag = 'section', ...rest }: { children: ReactNode; className?: string; as?: 'section' | 'div' | 'article'; 'aria-labelledby'?: string; 'aria-label'?: string }) {
  return <Tag className={`rounded-card border border-border bg-surface p-4 sm:p-5 ${className}`} {...rest}>{children}</Tag>
}

export function PageHeader({ title, intro, children }: { title: string; intro?: ReactNode; children?: ReactNode }) {
  return (
    <header className="mb-5 flex flex-col gap-3 sm:flex-row sm:items-end sm:justify-between">
      <div>
        <h1 className="text-2xl font-semibold sm:text-3xl">{title}</h1>
        {intro && <p className="mt-1 max-w-2xl text-muted">{intro}</p>}
      </div>
      {children}
    </header>
  )
}

export function UrduName({ text, className = '' }: { text?: string; className?: string }) {
  if (!text) return null
  return <span lang="ur" dir="rtl" className={`urdu ${className}`}>{text}</span>
}

const FRESH: Record<FreshnessStatus, { label: string; cls: string }> = {
  fresh: { label: 'Fresh', cls: 'bg-fresh-soft text-fresh' },
  delayed: { label: 'Delayed', cls: 'bg-delayed-soft text-delayed' },
  stale: { label: 'Stale', cls: 'bg-stale-soft text-stale' },
  source_unavailable: { label: 'Source unavailable', cls: 'bg-stale-soft text-stale' },
  no_data: { label: 'No data', cls: 'bg-bg text-muted' },
}

/** Freshness is always a word (+ age), never colour alone. */
export function FreshnessPill({ status, ageDays }: { status: FreshnessStatus; ageDays?: number | null }) {
  const f = FRESH[status] ?? FRESH.no_data
  const age = ageDays === null || ageDays === undefined ? '' : ageDays === 0 ? ' · today' : ageDays === 1 ? ' · 1 day old' : ` · ${ageDays} days old`
  return (
    <span className={`inline-flex items-center gap-1.5 whitespace-nowrap rounded-full px-2.5 py-0.5 text-xs font-medium ${f.cls}`}>
      <span aria-hidden className="h-1.5 w-1.5 rounded-full bg-current" />{f.label}{age}
    </span>
  )
}

/** "AMIS · 2 Dec 2026 · Fresh" — the provenance line under every number (DESIGN-BRIEF: Our World in Data). */
export function SourceLine({ source, date, status, ageDays }: { source: string; date: string | null; status?: FreshnessStatus; ageDays?: number | null }) {
  return (
    <p className="flex flex-wrap items-center gap-x-2 gap-y-1 text-sm text-muted">
      <span className="font-medium uppercase tracking-wide">{source}</span>
      <span aria-hidden>·</span>
      <span>Observed {formatDate(date)}</span>
      {status && <FreshnessPill status={status} ageDays={ageDays} />}
    </p>
  )
}

export function Change({ pct, label }: { pct: number | null | undefined; label?: string }) {
  const c = formatPct(pct)
  const cls = c.dir === 'up' ? 'text-fresh' : c.dir === 'down' ? 'text-stale' : 'text-muted'
  return (
    <span className={`num font-medium ${cls}`}>
      {c.text}
      {label && <span className="ml-1 font-normal text-muted">{label}</span>}
    </span>
  )
}

const FORECAST_LABEL: Record<ForecastStatus, string> = {
  served: 'Forecast available', unavailable: 'Not forecast', failed: 'Last run failed', no_forecast: 'No forecast yet',
}

export function ForecastStatusPill({ status }: { status: ForecastStatus }) {
  const cls = status === 'served' ? 'bg-forecast-soft text-forecast-text' : status === 'failed' ? 'bg-stale-soft text-stale' : 'bg-bg text-muted'
  return <span className={`inline-flex whitespace-nowrap rounded-full px-2.5 py-0.5 text-xs font-medium ${cls}`}>{FORECAST_LABEL[status]}</span>
}

export function Loading({ label = 'Loading', lines = 3 }: { label?: string; lines?: number }) {
  return (
    <div role="status" aria-live="polite" className="space-y-3">
      <span className="sr-only">{label}…</span>
      {Array.from({ length: lines }, (_, i) => (
        <div key={i} className="h-4 animate-pulse rounded bg-border" style={{ width: `${90 - i * 15}%` }} />
      ))}
    </div>
  )
}

export function ErrorState({ error, onRetry }: { error: unknown; onRetry?: () => void }) {
  const msg = error instanceof Error ? error.message : 'Something went wrong.'
  return (
    <div role="alert" className="rounded-card border border-stale/30 bg-stale-soft p-4 text-sm">
      <p className="font-medium text-stale">Could not load this data.</p>
      <p className="mt-1 text-text">{msg}</p>
      {onRetry && (
        <button type="button" onClick={onRetry} className="mt-3 rounded-md border border-border bg-surface px-3 py-1.5 font-medium hover:bg-bg">
          Try again
        </button>
      )}
    </div>
  )
}

export function EmptyState({ title, children }: { title: string; children?: ReactNode }) {
  return (
    <div className="rounded-card border border-dashed border-border bg-surface p-6 text-center">
      <p className="font-medium">{title}</p>
      {children && <div className="mx-auto mt-1 max-w-md text-sm text-muted">{children}</div>}
    </div>
  )
}

/** `full`: stretches to the container on phones (large tap targets), natural width from `sm` up. */
export function Segmented<T extends string>({ label, options, value, onChange, full = false }: { label: string; options: Array<{ value: T; label: string }>; value: T; onChange: (v: T) => void; full?: boolean }) {
  return (
    <div role="radiogroup" aria-label={label} className={`${full ? 'flex w-full sm:inline-flex sm:w-auto' : 'inline-flex'} rounded-card border border-border bg-muted-soft p-1`}>
      {options.map((o) => (
        <button key={o.value} type="button" role="radio" aria-checked={value === o.value} onClick={() => onChange(o.value)}
          className={`${full ? 'flex-1 sm:flex-none' : ''} rounded-md px-3.5 py-2 text-sm font-medium transition-colors duration-150 ${value === o.value ? 'bg-primary text-white' : 'text-muted hover:bg-surface hover:text-text'}`}>
          {o.label}
        </button>
      ))}
    </div>
  )
}

const TONE: Record<'good' | 'warn' | 'bad' | 'info' | 'neutral', string> = {
  good: 'bg-fresh-soft text-fresh', warn: 'bg-delayed-soft text-delayed', bad: 'bg-stale-soft text-stale',
  info: 'bg-primary-soft text-primary', neutral: 'bg-bg text-muted',
}

/** Small rounded status pill with a dot and a word: the word carries the meaning, the colour only repeats it. */
export function StatusPill({ tone, children }: { tone: keyof typeof TONE; children: ReactNode }) {
  return (
    <span className={`inline-flex items-center gap-1.5 whitespace-nowrap rounded-full px-2.5 py-0.5 text-xs font-medium ${TONE[tone]}`}>
      <span aria-hidden className="h-1.5 w-1.5 rounded-full bg-current" />{children}
    </span>
  )
}

const RUN_TONE: Record<string, keyof typeof TONE> = { success: 'good', partial: 'warn', failed: 'bad', running: 'info' }
export function RunStatusPill({ status }: { status: string }) {
  return <StatusPill tone={RUN_TONE[status] ?? 'neutral'}>{status.charAt(0).toUpperCase() + status.slice(1)}</StatusPill>
}

export function Stat({ label, value, sub }: { label: string; value: ReactNode; sub?: ReactNode }) {
  return (
    <div className="rounded-card border border-border bg-surface p-3">
      <p className="text-xs font-medium uppercase tracking-wide text-muted">{label}</p>
      <p className="num mt-1 text-lg font-semibold">{value}</p>
      {sub && <p className="mt-0.5 text-xs text-muted">{sub}</p>}
    </div>
  )
}

/** Wraps a chart with a "Show as table" toggle, so the data is readable without the chart (APP-05). */
export function ChartOrTable({ title, chart, table, footnote }: { title: string; chart: ReactNode; table: ReactNode; footnote?: ReactNode }) {
  const [asTable, setAsTable] = useState(false)
  return (
    <div>
      <div className="mb-2 flex items-center justify-between gap-2">
        <h2 className="text-base font-semibold">{title}</h2>
        <button type="button" onClick={() => setAsTable((v) => !v)} className="text-sm font-medium text-primary hover:text-primary-strong" aria-pressed={asTable}>
          {asTable ? 'Show chart' : 'Show as table'}
        </button>
      </div>
      {asTable ? <div className="max-h-96 overflow-auto">{table}</div> : chart}
      {footnote && <p className="mt-2 text-xs text-muted">{footnote}</p>}
    </div>
  )
}

/** rows = cells; each cell is rendered inside its own keyed <td> (so cell elements need no `key`).
 *  `align` gives each column's alignment: numbers are right-aligned so their digits line up. */
export function Table({ head, rows, caption, align = [], className = '' }: { head: string[]; rows: ReactNode[][]; caption?: string; align?: Array<'left' | 'right'>; className?: string }) {
  // right-aligned columns hold numbers: keep "Rs 84.68" on one line
  const al = (j: number) => (align[j] === 'right' ? 'whitespace-nowrap text-right' : 'text-left')
  return (
    <table className={`w-full border-collapse text-sm ${className}`}>
      {caption && <caption className="sr-only">{caption}</caption>}
      <thead>
        <tr>{head.map((h, j) => <th key={h + j} scope="col" className={`sticky top-0 border-b border-border bg-surface px-2 py-2 text-xs font-medium text-muted ${al(j)}`}>{h}</th>)}</tr>
      </thead>
      <tbody>
        {rows.map((r, i) => (
          <tr key={i} className="border-b border-border last:border-0">
            {r.map((c, j) => <td key={j} className={`num px-2 py-2 align-top ${al(j)}`}>{c}</td>)}
          </tr>
        ))}
      </tbody>
    </table>
  )
}
