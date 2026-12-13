import { useEffect, useId, useLayoutEffect, useRef, useState, type KeyboardEvent, type ReactNode } from 'react'
import type { ForecastStatus, FreshnessStatus } from '../api/types'
import { scrubModelNames } from '../lib/brand'
import { formatAgeDays, formatDate, formatPct, MISSING, priceDigits, unitMark } from '../lib/format'
import { usePhone } from '../lib/useMedia'
import { IconChart, IconRetry, IconTable } from './icons'

type CardProps = { children: ReactNode; className?: string; as?: 'section' | 'div' | 'article'; id?: string; 'aria-labelledby'?: string; 'aria-label'?: string }

/** A panel: white surface, 1 px border, no shadow (flat; only floating layers cast shadows). */
export function Card({ children, className = '', as: Tag = 'section', ...rest }: CardProps) {
  return <Tag className={`rounded-card border border-border bg-surface p-4 sm:p-6 ${className}`} {...rest}>{children}</Tag>
}

/** Page title (serif) with a one-sentence plain-language intro and an optional right-hand slot; sets the document title. */
export function PageHeader({ title, intro, children }: { title: string; intro?: ReactNode; children?: ReactNode }) {
  // The title sits on the layout's navy band: the band reads this header's bottom edge (BAND_PAD below it) from
  // --band-h on the nearest [data-band-root], so it always ends just under the intro, however long the intro is.
  const ref = useRef<HTMLElement>(null)
  useLayoutEffect(() => {
    const el = ref.current
    const root = el?.closest<HTMLElement>('[data-band-root]')
    if (!el || !root) return
    const set = () => root.style.setProperty('--band-h', `${el.getBoundingClientRect().bottom - root.getBoundingClientRect().top + BAND_PAD}px`)
    set()
    const ro = new ResizeObserver(set)
    ro.observe(el)
    return () => { ro.disconnect(); root.style.removeProperty('--band-h') }
  }, [])
  return (
    <header ref={ref} className="mb-14 flex flex-col gap-4 sm:mb-16 sm:flex-row sm:items-end sm:justify-between">
      <title>{`${title} | Zariya`}</title>
      <div className="min-w-0">
        <h1 className="display text-page-title font-semibold text-night-text lg:text-page-title-lg">{title}</h1>
        <span aria-hidden className="mt-3 block h-1 w-12 rounded-full bg-pink" />
        {intro && <p className="mt-3 max-w-[var(--measure-intro)] text-body text-night-muted">{intro}</p>}
      </div>
      {children && <div className="shrink-0">{children}</div>}
    </header>
  )
}

const BAND_PAD = 32   // px of navy band below the page intro

/** The scope of the page (city, commodity) in one strip under the title, so every page sets its scope the same way. */
export function ScopeBar({ children }: { children: ReactNode }) {
  return <div role="group" aria-label="Scope" className="mb-4 flex flex-col gap-3 sm:mb-6 sm:flex-row sm:flex-wrap sm:items-end sm:gap-5">{children}</div>
}

/** An in-page index for long pages: sticky under the top bar on phones (top of the window on wide screens), one link
 *  per section. Sections need an id and `scroll-mt-*` so their heading is not hidden under the bar. */
export function SectionIndex({ items }: { items: Array<{ id: string; label: string }> }) {
  return (
    <nav aria-label="On this page" className="sticky top-14 z-[var(--z-sticky)] -mx-4 mb-5 border-b border-border bg-bg px-4 py-2 sm:-mx-6 sm:px-6 lg:top-0 lg:-mx-10 lg:px-10">
      {/* on narrow screens the links scroll sideways; the right edge fades while more links are off screen */}
      <ScrollX>
        <ul className="flex gap-1">
          {items.map((it) => (
            <li key={it.id} className="shrink-0">
              <a href={`#${it.id}`} className="inline-flex min-h-9 items-center rounded-control px-2.5 text-sm font-medium whitespace-nowrap text-muted hover:bg-surface hover:text-text">{it.label}</a>
            </li>
          ))}
        </ul>
      </ScrollX>
    </nav>
  )
}

/** Margin kept above a section when an index link scrolls to it (top bar + index on phones, index on desktop). */
export const sectionAnchor = 'scroll-mt-32 lg:scroll-mt-16'

/** A heading for a panel, with optional controls on the right. */
export function PanelHeader({ id, title, children, sub }: { id?: string; title: ReactNode; children?: ReactNode; sub?: ReactNode }) {
  return (
    <div className="mb-4 flex flex-wrap items-start justify-between gap-x-4 gap-y-2">
      <div className="min-w-0">
        <h2 id={id} className="section-title">{title}</h2>
        {sub && <p className="mt-0.5 text-sm text-muted">{sub}</p>}
      </div>
      {children}
    </div>
  )
}

export function UrduName({ text, className = '' }: { text?: string; className?: string }) {
  if (!text) return null
  // <bdi> isolates the right-to-left name, so surrounding brackets and punctuation keep their order
  // (layout and size classes go on the <bdi>, so the name stays a single flex item; the span carries the Urdu face)
  return <bdi className={className}><span lang="ur" dir="rtl" className="urdu">{text}</span></bdi>
}

const FRESH: Record<FreshnessStatus, { label: string; cls: string }> = {
  fresh: { label: 'Fresh', cls: 'bg-fresh-soft text-fresh' },
  delayed: { label: 'Delayed', cls: 'bg-delayed-soft text-delayed' },
  stale: { label: 'Stale', cls: 'bg-stale-soft text-stale' },
  source_unavailable: { label: 'Source unavailable', cls: 'bg-stale-soft text-stale' },
  no_data: { label: 'No data', cls: 'bg-sunken text-muted' },
}

const pill = 'inline-flex items-center gap-1.5 whitespace-nowrap rounded-full px-2.5 py-[0.2rem] text-xs font-medium leading-4'

const compactPill = 'inline-flex items-center gap-1.5 whitespace-nowrap text-xs font-medium leading-4'

/** Freshness is always a word (+ age), never colour alone. `compact`: dot and word only, no fill (dense lists). */
export function FreshnessPill({ status, ageDays, compact = false }: { status: FreshnessStatus; ageDays?: number | null; compact?: boolean }) {
  const f = FRESH[status] ?? FRESH.no_data
  const age = ageDays === null || ageDays === undefined ? '' : ` · ${formatAgeDays(ageDays)}`
  if (compact) {
    return (
      <span className={`${compactPill} ${f.cls.split(' ').find((c) => c.startsWith('text-'))}`}>
        <span aria-hidden className="size-1.5 rounded-full bg-current" />{f.label}{age}
      </span>
    )
  }
  return (
    <span className={`${pill} ${f.cls}`}>
      <span aria-hidden className="size-1.5 rounded-full bg-current" />{f.label}{age}
    </span>
  )
}

/** The provenance line under every number (DESIGN-BRIEF, Our World in Data): source | observed date | freshness. */
export function SourceLine({ source, date, status, ageDays }: { source: string; date: string | null; status?: FreshnessStatus; ageDays?: number | null }) {
  return (
    <p className="flex flex-wrap items-center gap-x-2.5 gap-y-1.5 text-sm text-muted">
      <span className="font-semibold text-text">{source}</span>
      <span aria-hidden className="h-3.5 w-px bg-border-strong" />
      <span className="num">Observed {formatDate(date)}</span>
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
      {label && <span className="ml-1.5 font-normal text-muted">{label}</span>}
    </span>
  )
}

const FORECAST_LABEL: Record<ForecastStatus, string> = {
  served: 'Forecast available', unavailable: 'Not forecast', out_of_season: 'Out of season', failed: 'Last run failed', no_forecast: 'No forecast yet',
}

export function ForecastStatusPill({ status }: { status: ForecastStatus }) {
  const cls = status === 'served' ? 'bg-forecast-soft text-forecast-text' : status === 'failed' ? 'bg-stale-soft text-stale' : 'bg-sunken text-muted'
  return <span className={`${pill} ${cls}`}>{FORECAST_LABEL[status]}</span>
}

/** Structural skeleton: grey bars where the content will be. Announced once to screen readers. */
export function Loading({ label = 'Loading', lines = 3 }: { label?: string; lines?: number }) {
  return (
    <div role="status" aria-live="polite" className="space-y-3 py-1">
      <span className="sr-only">{label}…</span>
      {Array.from({ length: lines }, (_, i) => (
        <div key={i} className="skeleton h-3.5" style={{ width: `${92 - ((i * 17) % 45)}%` }} />
      ))}
    </div>
  )
}

/** What failed and how to fix it, next to where it happened. Never shows old numbers instead. */
export function ErrorState({ error, onRetry }: { error: unknown; onRetry?: () => void }) {
  const msg = scrubModelNames(error instanceof Error ? error.message : 'Something went wrong.')
  return (
    <div role="alert" className="rounded-card border border-stale/25 bg-stale-soft px-4 py-3.5 text-sm">
      <p className="font-medium text-stale">Could not load this data</p>
      <p className="mt-0.5 text-text">{msg}</p>
      {onRetry && (
        <button type="button" onClick={onRetry} className="btn btn-secondary btn-sm mt-3">
          <IconRetry size={15} />Try again
        </button>
      )}
    </div>
  )
}

export function EmptyState({ title, children, action }: { title: string; children?: ReactNode; action?: ReactNode }) {
  return (
    <div className="rounded-card border border-dashed border-border-strong bg-surface px-6 py-8 text-center">
      <p className="font-medium">{title}</p>
      {children && <div className="mx-auto mt-1 max-w-md text-sm text-muted">{children}</div>}
      {action && <div className="mt-4">{action}</div>}
    </div>
  )
}

/** A radio group drawn as a segmented control. Arrow keys move the selection (WAI-ARIA radio group).
 *  `full`: stretches to the container on phones (large tap targets), natural width from `sm` up. */
export function Segmented<T extends string>({ label, options, value, onChange, full = false, size = 'md' }: {
  label: string; options: Array<{ value: T; label: string }>; value: T; onChange: (v: T) => void; full?: boolean; size?: 'sm' | 'md'
}) {
  const refs = useRef<Array<HTMLButtonElement | null>>([])
  const onKey = (e: KeyboardEvent, i: number) => {
    const d = e.key === 'ArrowRight' || e.key === 'ArrowDown' ? 1 : e.key === 'ArrowLeft' || e.key === 'ArrowUp' ? -1 : 0
    if (!d) return
    e.preventDefault()
    const j = (i + d + options.length) % options.length
    onChange(options[j].value)
    refs.current[j]?.focus()
  }
  return (
    <div role="radiogroup" aria-label={label}
      className={`${full ? 'flex w-full sm:inline-flex sm:w-auto' : 'inline-flex max-w-full overflow-x-auto'} gap-0.5 rounded-[8px] bg-sunken p-[3px]`}>
      {options.map((o, i) => {
        const on = value === o.value
        return (
          <button key={o.value} ref={(el) => { refs.current[i] = el }} type="button" role="radio" aria-checked={on} tabIndex={on ? 0 : -1}
            onClick={() => onChange(o.value)} onKeyDown={(e) => onKey(e, i)}
            className={`${full ? 'flex-1 sm:flex-none' : ''} whitespace-nowrap rounded-md font-medium transition-[background-color,color,box-shadow] duration-150
              ${size === 'sm' ? 'px-2.5 py-1 text-[0.8125rem]' : 'min-h-10 px-3.5 py-[0.45rem] text-sm sm:min-h-0'}
              ${on ? 'bg-surface text-primary shadow-[0_1px_2px_rgb(20_32_48/0.08),0_0_0_1px_rgb(20_32_48/0.06)]' : 'text-muted hover:text-text'}`}>
            {o.label}
          </button>
        )
      })}
    </div>
  )
}

const TONE: Record<'good' | 'warn' | 'bad' | 'info' | 'neutral', string> = {
  good: 'bg-fresh-soft text-fresh', warn: 'bg-delayed-soft text-delayed', bad: 'bg-stale-soft text-stale',
  info: 'bg-primary-soft text-primary', neutral: 'bg-sunken text-muted',
}

/** Small rounded status pill with a dot and a word: the word carries the meaning, the colour only repeats it. */
export function StatusPill({ tone, children, compact = false }: { tone: keyof typeof TONE; children: ReactNode; compact?: boolean }) {
  return (
    <span className={compact ? `${compactPill} ${TONE[tone].split(' ')[1]}` : `${pill} ${TONE[tone]}`}>
      <span aria-hidden className="size-1.5 rounded-full bg-current" />{children}
    </span>
  )
}

const RUN_TONE: Record<string, keyof typeof TONE> = { success: 'good', partial: 'warn', failed: 'bad', running: 'info' }
export function RunStatusPill({ status }: { status: string }) {
  return <StatusPill tone={RUN_TONE[status] ?? 'neutral'}>{status.charAt(0).toUpperCase() + status.slice(1)}</StatusPill>
}

/** One figure in a ledger grid (see StatGrid): label, value, optional note (wraps; never cut off). No box of its own. */
export function Stat({ label, value, sub }: { label: string; value: ReactNode; sub?: ReactNode }) {
  return (
    <div className="min-w-0 bg-surface px-4 py-3.5">
      <p className="text-xs font-medium text-muted">{label}</p>
      <p className="num mt-1 text-lg font-semibold">{value}</p>
      {sub && <p className="mt-0.5 text-xs text-muted">{sub}</p>}
    </div>
  )
}

/** Figures laid out like a ledger: one outer border, hairlines between cells (not a grid of separate cards). */
export function StatGrid({ children, cols = 4 }: { children: ReactNode; cols?: 2 | 3 | 4 }) {
  const c = cols === 4 ? 'sm:grid-cols-4' : cols === 3 ? 'sm:grid-cols-3' : ''
  return <div className={`grid grid-cols-2 gap-px overflow-hidden rounded-card border border-border bg-border ${c}`}>{children}</div>
}

/** Wraps a chart with a "Show as table" toggle, so the data is readable without the chart (APP-05). */
export function ChartOrTable({ title, chart, table, footnote }: { title: string; chart: ReactNode; table: ReactNode; footnote?: ReactNode }) {
  const [asTable, setAsTable] = useState(false)
  return (
    <figure className="m-0">
      <figcaption className="mb-3 flex items-center justify-between gap-3">
        <h2 className="section-title">{title}</h2>
        <button type="button" onClick={() => setAsTable((v) => !v)} aria-pressed={asTable}
          className="inline-flex shrink-0 items-center gap-1.5 rounded-md px-2 py-1 text-sm font-medium text-primary transition-colors duration-150 hover:bg-primary-soft">
          {asTable ? <IconChart size={15} /> : <IconTable size={15} />}{asTable ? 'Show chart' : 'Show as table'}
        </button>
      </figcaption>
      {asTable ? <div className="max-h-96 overflow-auto rounded-md border border-border px-3">{table}</div> : chart}
      {footnote && <p className="mt-3 border-t border-border pt-3 text-xs text-muted">{footnote}</p>}
    </figure>
  )
}

/** rows = cells; each cell is rendered inside its own keyed <td> (so cell elements need no `key`).
 *  `align` gives each column's alignment: numbers are right-aligned and tabular so their digits line up.
 *  `stack`: below 640 px each row becomes a block (first cell as its title, the rest as label-value pairs), so a wide
 *  table never pushes the page sideways. `limit`: show that many rows and a "Show all" button (never a fixed height
 *  that cuts rows off). */
export function Table({ head, rows, caption, align = [], className = '', stack = false, limit }: {
  head: string[]; rows: ReactNode[][]; caption?: string; align?: Array<'left' | 'right'>; className?: string; stack?: boolean; limit?: number
}) {
  const phone = usePhone()
  const [all, setAll] = useState(false)
  const capped = limit != null && !all && rows.length > limit
  const shown = capped ? rows.slice(0, limit) : rows
  const more = limit != null && rows.length > limit && (
    <button type="button" onClick={() => setAll((v) => !v)} className="btn btn-secondary btn-sm mt-3">
      {all ? `Show the first ${limit}` : `Show all ${rows.length}`}
    </button>
  )
  if (stack && phone) return <><StackedRows head={head} rows={shown} caption={caption} />{more}</>
  // right-aligned columns hold numbers: keep "Rs 84.68" on one line
  const al = (j: number) => (align[j] === 'right' ? 'whitespace-nowrap text-right' : 'text-left')
  return (
    <>
      <table className={`w-full border-collapse text-sm ${className}`}>
        {caption && <caption className="sr-only">{caption}</caption>}
        <thead>
          <tr>{head.map((h, j) => <th key={h + j} scope="col" className={`sticky top-0 z-[1] border-b border-border bg-surface px-3 py-2.5 text-xs font-medium text-muted first:pl-0 last:pr-0 ${al(j)}`}>{h}</th>)}</tr>
        </thead>
        <tbody>
          {shown.map((r, i) => (
            <tr key={i} className="border-b border-border transition-colors duration-150 last:border-0 hover:bg-bg/70">
              {r.map((c, j) => <td key={j} className={`num px-3 py-2.5 align-top first:pl-0 last:pr-0 ${al(j)}`}>{c}</td>)}
            </tr>
          ))}
        </tbody>
      </table>
      {more}
    </>
  )
}

/** A table on a phone: one block per row, its first cell as the title and every other cell under its column name. */
function StackedRows({ head, rows, caption }: { head: string[]; rows: ReactNode[][]; caption?: string }) {
  return (
    <ul aria-label={caption} className="divide-y divide-border">
      {rows.map((r, i) => (
        <li key={i} className="py-3 first:pt-1">
          <div className="font-medium">{r[0]}</div>
          <dl className="mt-1.5 grid grid-cols-[auto_minmax(0,1fr)] gap-x-4 gap-y-1 text-sm">
            {r.slice(1).map((c, j) => (
              <div key={j} className="contents">
                <dt className="text-muted">{head[j + 1]}</dt>
                <dd className="num m-0 min-w-0 text-right">{c}</dd>
              </div>
            ))}
          </dl>
        </li>
      ))}
    </ul>
  )
}

/** A wide grid (heatmap, matrix) that scrolls sideways on small screens. The right edge fades while there is more
 *  to see, so the scroll is discoverable; the first column of the table inside should be sticky (`stickyCol`). */
export function ScrollX({ children }: { children: ReactNode }) {
  const ref = useRef<HTMLDivElement>(null)
  const [more, setMore] = useState(false)
  useEffect(() => {
    const el = ref.current
    if (!el) return
    const check = () => setMore(el.scrollWidth - el.clientWidth - el.scrollLeft > 2)
    check()
    el.addEventListener('scroll', check, { passive: true })
    window.addEventListener('resize', check)
    return () => { el.removeEventListener('scroll', check); window.removeEventListener('resize', check) }
  }, [])
  return (
    <div ref={ref} className={`overflow-x-auto ${more ? '[mask-image:linear-gradient(to_right,black_calc(100%-2rem),transparent)]' : ''}`}>
      {children}
    </div>
  )
}

/** Classes for the row-header cell of a scrolling grid: it stays put while the cells scroll under it. */
export const stickyCol = 'sticky left-0 z-[1] bg-surface'

/** The unit after a price in a mixed list, shown only when it is not the usual kg ("/dozen"). */
export function UnitMark({ unit }: { unit: string | null | undefined }) {
  const m = unitMark(unit)
  return m ? <span className="ml-0.5 text-xs font-normal text-muted">{m}</span> : null
}

/** A price as a figure: "Rs" set smaller and muted, the digits in the serif. Observed prices keep their paisa ("70.00");
 *  a forecast is whole rupees in the forecast colour. `old`: an observation that is not fresh is shown in muted ink. */
export function PriceFigure({ value, kind = 'observed', old = false, className = '' }: {
  value: number | null | undefined; kind?: 'observed' | 'forecast'; old?: boolean; className?: string
}) {
  if (value === null || value === undefined) return <span className={`figure text-muted ${className}`}>{MISSING}</span>
  const ink = kind === 'forecast' ? 'text-forecast-text' : old ? 'text-muted' : 'text-text'
  return (
    <span className={`figure whitespace-nowrap ${ink} ${className}`}>
      <span className="text-[max(0.55em,0.8125rem)] font-medium tracking-normal text-muted">Rs&nbsp;</span>{priceDigits(value, kind)}
    </span>
  )
}

/** A native <details>: the summary is a real button for keyboards and screen readers; the chevron turns when open. */
export function Disclosure({ summary, children, className = '' }: { summary: ReactNode; children: ReactNode; className?: string }) {
  return (
    <details className={`group ${className}`}>
      <summary className="inline-flex cursor-pointer list-none items-center gap-1.5 rounded-control font-medium text-primary select-none hover:text-primary-strong [&::-webkit-details-marker]:hidden">
        <svg aria-hidden viewBox="0 0 16 16" className="size-3.5 transition-transform duration-[var(--motion-fast)] group-open:rotate-90" fill="none" stroke="currentColor" strokeWidth="1.8" strokeLinecap="round" strokeLinejoin="round"><path d="m6 4 4 4-4 4" /></svg>
        {summary}
      </summary>
      <div className="mt-2">{children}</div>
    </details>
  )
}

/** A short explanation that opens on hover, on keyboard focus and on tap (phones have no hover); Esc closes it. */
export function Tooltip({ label, children }: { label: ReactNode; children: ReactNode }) {
  const [open, setOpen] = useState(false)
  const id = useId()
  useEffect(() => {
    if (!open) return
    const onKey = (e: globalThis.KeyboardEvent) => { if (e.key === 'Escape') setOpen(false) }
    document.addEventListener('keydown', onKey)
    return () => document.removeEventListener('keydown', onKey)
  }, [open])
  return (
    <span className="relative inline-flex" onMouseEnter={() => setOpen(true)} onMouseLeave={() => setOpen(false)}>
      <button type="button" aria-describedby={open ? id : undefined} onClick={() => setOpen(true)}
        onFocus={() => setOpen(true)} onBlur={() => setOpen(false)}
        className="inline-flex cursor-help items-center rounded-control text-left">
        {children}
      </button>
      {open && (
        <span role="tooltip" id={id}
          className="fade-in absolute bottom-full left-1/2 z-[var(--z-popover)] mb-2 w-max max-w-[16rem] -translate-x-1/2 rounded-control bg-text px-2.5 py-1.5 text-xs leading-snug font-normal text-surface shadow-[var(--shadow-float)]">
          {label}
        </span>
      )}
    </span>
  )
}

/** One checkbox style for filters: a chip that fills with the primary tint and shows a tick when on. */
export function CheckboxChip({ checked, onChange, children, disabled = false }: { checked: boolean; onChange: (checked: boolean) => void; children: ReactNode; disabled?: boolean }) {
  return (
    <label className="inline-flex min-h-11 cursor-pointer items-center has-[:disabled]:cursor-not-allowed has-[:disabled]:border-dashed has-[:disabled]:text-muted gap-2 rounded-control border border-border-strong bg-surface px-3 text-sm transition-colors duration-[var(--motion-fast)] hover:border-faint has-[:checked]:border-primary-line has-[:checked]:bg-primary-soft has-[:focus-visible]:outline-2 has-[:focus-visible]:outline-offset-2 has-[:focus-visible]:outline-primary sm:min-h-9">
      <input type="checkbox" className="peer sr-only" checked={checked} disabled={disabled} onChange={(e) => onChange(e.target.checked)} />
      <span aria-hidden className="grid size-4 shrink-0 place-items-center rounded-[4px] border border-border-strong bg-surface text-white peer-checked:border-primary peer-checked:bg-primary">
        {checked && <svg viewBox="0 0 16 16" className="size-3" fill="none" stroke="currentColor" strokeWidth="2.2" strokeLinecap="round" strokeLinejoin="round"><path d="m3.5 8.5 3 3 6-7" /></svg>}
      </span>
      {children}
    </label>
  )
}

/** Where today's price sits between a low and a high: a dot on a line, both ends written in rupees. */
export function RangeDot({ low, high, position, label = 'of the past-year range' }: { low: number | null; high: number | null; position: number | null; label?: string }) {
  if (position == null || low == null || high == null) return <span className="text-muted">{MISSING}</span>
  const pct = Math.max(0, Math.min(100, position))
  return (
    <span className="flex min-w-[11rem] items-center gap-2 text-xs text-muted">
      <span className="num whitespace-nowrap">Rs&nbsp;{Math.round(low)}</span>
      <span className="relative h-1.5 flex-1 rounded-full bg-sunken" aria-hidden>
        <span className="absolute top-1/2 size-2.5 -translate-x-1/2 -translate-y-1/2 rounded-full bg-primary ring-2 ring-surface" style={{ left: `${pct}%` }} />
      </span>
      <span className="num whitespace-nowrap">Rs&nbsp;{Math.round(high)}</span>
      <span className="sr-only">{`today at ${Math.round(pct)} % ${label}`}</span>
    </span>
  )
}
