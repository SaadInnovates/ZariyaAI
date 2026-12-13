import { lazy, Suspense, useEffect, useRef, useState, useSyncExternalStore } from 'react'
import { formatDate, formatMonth, formatPrice, titleCase, unitWord } from '../../lib/format'
import { FIELD_WEEKS, useFieldData, type FieldRow } from './fieldData'
import { FieldSvg } from './FieldSvg'

const FieldScene = lazy(() => import('./FieldScene'))

const reducedQuery = '(prefers-reduced-motion: reduce)'
const subscribeReduced = (cb: () => void) => {
  const m = window.matchMedia?.(reducedQuery)
  m?.addEventListener?.('change', cb)
  return () => m?.removeEventListener?.('change', cb)
}
const useReducedMotion = () => useSyncExternalStore(subscribeReduced, () => window.matchMedia?.(reducedQuery).matches ?? false, () => false)

function hasWebGL(): boolean {
  try {
    const c = document.createElement('canvas')
    return Boolean(c.getContext('webgl2') ?? c.getContext('webgl'))
  } catch {
    return false
  }
}

/** Few cores or little memory: a lighter render (lower pixel ratio, no antialiasing). */
function isLowPower(): boolean {
  const n = navigator as Navigator & { deviceMemory?: number }
  return (n.hardwareConcurrency ?? 8) <= 4 || (n.deviceMemory ?? 8) <= 4
}

type Hover = { row: number; week: number | null }

function readout(rows: FieldRow[], h: Hover): string {
  const r = rows[h.row]
  if (!r) return ''
  if (h.week == null) {
    return `${r.name}: latest price ${formatPrice(r.latest.price)} per ${unitWord(r.unit)}, observed ${formatDate(r.latest.date)}${r.forecast.length ? '. The dashed tip is its forecast' : ''}.`
  }
  const v = r.values[h.week]
  const d = formatDate(r.dates[h.week])
  return v == null ? `${r.name}, week ending ${d}: no AMIS price that week.` : `${r.name}, week ending ${d}: ${formatPrice(v)} per ${unitWord(r.unit)} (weekly average).`
}

/** The landing page's price field: real AMIS weekly series as the furrows of a field before dawn.
 *  WebGL when it works (lazy-loaded); otherwise, and while the 3D code loads, a static SVG of the same data. */
export function FieldHero() {
  const { data, status } = useFieldData()
  const rows = data?.rows ?? null
  const weeks = rows?.[0]?.dates.length || FIELD_WEEKS + 1
  const reduced = useReducedMotion()
  const [webgl] = useState(() => typeof window !== 'undefined' && hasWebGL())
  const [lowPower] = useState(() => typeof navigator !== 'undefined' && isLowPower())
  const [hover, setHover] = useState<Hover | null>(null)
  const labelRefs = useRef<Array<HTMLElement | null>>([])
  const box = useRef<HTMLDivElement>(null)
  const [visible, setVisible] = useState(true)

  // stop following the pointer once the field has scrolled out of view
  useEffect(() => {
    if (!box.current || typeof IntersectionObserver === 'undefined') return
    const io = new IntersectionObserver(([e]) => setVisible(e.isIntersecting))
    io.observe(box.current)
    return () => io.disconnect()
  }, [])

  const caption = status === 'ready' && data
    ? `Weekly wholesale averages in the ${titleCase(data.city)} AMIS mandi, ${formatMonth(data.from)} to ${formatMonth(data.to)}. Each furrow is one commodity; its height is the price against that commodity's own two-year average. Dashed amber tips are forecasts, not prices.`
    : status === 'loading'
      ? 'Loading two years of weekly AMIS prices…'
      : 'Prices could not be loaded just now, so the field is flat. The dashboard shows the latest published rates.'

  return (
    <div ref={box} className="relative flex h-full w-full flex-col">
      {/* the field; on phones the names and caption sit below it, on wide screens the caption overlays the foreground */}
      <div className="relative min-h-0 flex-1">
        <div className="absolute inset-0">
          {webgl ? (
            <Suspense fallback={<FieldSvg rows={rows} weeks={weeks} highlight={hover?.row ?? null} />}>
              <FieldScene rows={rows} weeks={weeks} reducedMotion={reduced} paused={!visible} lowPower={lowPower} highlight={hover?.row ?? null}
                labelRefs={labelRefs} onHover={(h) => setHover(h ? { row: h.row, week: h.week } : null)} />
            </Suspense>
          ) : (
            <FieldSvg rows={rows} weeks={weeks} highlight={hover?.row ?? null} />
          )}
        </div>

        {/* furrow labels: pinned to the 3D furrows each frame (a plain list on phones); focusable, so the field can be read from the keyboard */}
        {webgl && rows && (
          <ul aria-label="Commodities in the field, front to back"
            className="pointer-events-none absolute inset-x-0 bottom-0 z-10 m-0 flex list-none flex-wrap gap-1 px-3 pb-1 sm:inset-0 sm:block sm:overflow-hidden sm:p-0">
            {rows.map((r, i) => (
              <li key={r.id} ref={(el) => { labelRefs.current[i] = el }}
                className="max-sm:transform-none! max-sm:opacity-100! sm:absolute sm:top-0 sm:left-0" style={{ opacity: 0 }}>
                <button type="button" onMouseEnter={() => setHover({ row: i, week: null })} onMouseLeave={() => setHover(null)}
                  onFocus={() => setHover({ row: i, week: null })} onBlur={() => setHover(null)}
                  className={`pointer-events-auto rounded px-1.5 py-0.5 text-[0.8125rem] font-medium whitespace-nowrap transition-colors duration-150 focus-visible:outline-night-text max-sm:bg-night/70 ${hover?.row === i ? 'text-white' : 'text-night-muted hover:text-night-text'}`}>
                  {r.name}
                </button>
              </li>
            ))}
          </ul>
        )}
      </div>

      <div className="pointer-events-none z-10 lg:absolute lg:inset-x-0 lg:bottom-0 lg:bg-gradient-to-t lg:from-night/90 lg:via-night/55 lg:to-transparent lg:pt-10">
       <div className="mx-auto w-full max-w-[76rem] px-4 pt-2 pb-5 sm:px-6 lg:px-10 lg:pb-5">
        <p aria-live="polite" className="min-h-[1.25rem] text-sm font-medium text-night-text">
          {rows && hover ? readout(rows, hover) : rows ? <span className="font-normal text-night-muted">Point at a furrow, or tab to its name, to read its prices.</span> : null}
        </p>
        <p className="mt-1 max-w-[70ch] text-xs text-night-muted">{caption}</p>
       </div>
      </div>
    </div>
  )
}
