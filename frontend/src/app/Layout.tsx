import { lazy, Suspense, useCallback, useEffect, useRef, useState, type RefObject } from 'react'
import { Link, NavLink, Outlet } from 'react-router'
import { useDataHealth } from '../api/hooks'
import { FreshnessPill } from '../components/ui'
import { IconClose, IconMenu } from '../components/icons'
import { formatDate } from '../lib/format'
import { DATA_CREDITS } from '../lib/scope'
import { NAV_GROUPS } from './nav'

export function Wordmark({ tone = 'ink', size = 'md' }: { tone?: 'ink' | 'night'; size?: 'md' | 'lg' }) {
  return (
    <span className="flex items-baseline gap-2">
      <span className={`display font-semibold ${size === 'lg' ? 'text-[1.7rem]' : 'text-[1.4rem]'} ${tone === 'night' ? 'text-night-text' : 'text-text'}`}>Zariya</span>
      <span lang="ur" dir="rtl" className={`urdu text-[0.95rem] ${tone === 'night' ? 'text-night-muted' : 'text-muted'}`}>ذریعہ</span>
    </span>
  )
}

function SkipLink() {
  return (
    <a href="#main" className="sr-only focus:not-sr-only focus:fixed focus:left-3 focus:top-3 focus:z-50 focus:rounded-md focus:bg-surface focus:px-3 focus:py-2 focus:shadow-[var(--shadow-float)]">
      Skip to content
    </a>
  )
}

/** The application shell (redesign brief, phase 2). From 1024 px: a sticky, full-height grouped sidebar. Below it: a top
 *  bar whose Menu button opens the same navigation in a sheet over a scrim (focus trapped, Esc or scrim closes it,
 *  focus returns to the Menu button). The latest AMIS observation date is in both, so freshness is always one look away. */
const AmbientWave = lazy(() => import('../components/AmbientWave'))

/** The 3D band accent (and its ~190 kB of three.js) only where it is cheap: wide screens, motion allowed, a capable
 *  device. Phones get the plain navy band, so app pages stay fast on them. */
function wantsWave(): boolean {
  if (typeof window === 'undefined' || !window.matchMedia) return false
  const n = navigator as Navigator & { deviceMemory?: number }
  return window.matchMedia('(min-width: 768px)').matches && !window.matchMedia('(prefers-reduced-motion: reduce)').matches
    && (n.hardwareConcurrency ?? 8) > 4 && (n.deviceMemory ?? 8) > 4
}

export function Layout() {
  const [open, setOpen] = useState(false)
  const menuButton = useRef<HTMLButtonElement>(null)
  const [wave] = useState(wantsWave)
  const close = useCallback(() => { setOpen(false); menuButton.current?.focus() }, [])

  return (
    <div className="min-h-dvh lg:grid lg:grid-cols-[var(--sidebar-width)_minmax(0,1fr)]">
      <SkipLink />
      {/* the grid column carries the surface and the rule the whole page height; the sidebar inside stays in view */}
      <div className="hidden bg-night text-night-text lg:block">
        <aside className="sticky top-0 flex h-dvh flex-col">
          <div className="px-5 pt-6 pb-5">
            <Link to="/" aria-label="Zariya home"><Wordmark tone="night" /></Link>
          </div>
          <SidebarNav label="Main" className="flex-1 overflow-y-auto px-3" />
          <div className="border-t border-night-rule px-5 py-4"><LatestObservation /></div>
        </aside>
      </div>

      <TopBar open={open} onOpen={() => setOpen(true)} buttonRef={menuButton} />
      {open && <MenuSheet onClose={close} onNavigate={() => setOpen(false)} />}

      <div data-band-root className="relative flex min-w-0 flex-col">
        {/* the navy band behind each page title (its height follows the PageHeader), with the light 3D accent */}
        <div aria-hidden className="pointer-events-none absolute inset-x-0 top-0 h-[var(--band-h,0px)] overflow-hidden bg-night">
          <div className="absolute inset-y-0 right-0 w-full [mask-image:linear-gradient(90deg,transparent_0%,rgb(0_0_0/0.35)_35%,black_70%)] sm:w-[75%]">
            {wave && <Suspense fallback={null}><AmbientWave /></Suspense>}
          </div>
        </div>
        <main id="main" className="relative w-full max-w-[var(--content-max)] flex-1 px-4 pt-5 pb-10 sm:px-6 sm:pt-8 lg:px-10 lg:pt-10">
          <Outlet />
        </main>
        <AppFooter />
      </div>
    </div>
  )
}

/** The grouped navigation; the same list in the sidebar and in the menu sheet. Selected = soft fill, primary text and
 *  a 3 px primary bar on the left (three cues, not colour alone). */
function SidebarNav({ label, className = '', onNavigate }: { label: string; className?: string; onNavigate?: () => void }) {
  return (
    <nav aria-label={label} className={className}>
      {NAV_GROUPS.map((g) => (
        <div key={g.label} className="pt-5 first:pt-0">
          <p className="px-3 pb-1.5 text-label lg:text-label-lg font-medium text-night-muted">{g.label}</p>
          <ul className="space-y-0.5">
            {g.items.map((n) => (
              <li key={n.to}>
                <NavLink to={n.to} onClick={onNavigate}
                  className={({ isActive }) => `group relative flex min-h-11 items-center gap-2.5 rounded-control px-3 text-[0.9375rem] transition-colors duration-[var(--motion-fast)] lg:min-h-9 lg:text-sm
                    ${isActive ? 'bg-night-raised font-medium text-night-text before:absolute before:inset-y-1.5 before:left-0 before:w-[3px] before:rounded-full before:bg-pink' : 'text-night-muted hover:bg-night-raised hover:text-night-text'}`}>
                  {({ isActive }) => (<>
                    <n.icon size={18} className={isActive ? 'text-pink' : 'text-night-muted group-hover:text-night-text'} />
                    <span>{n.label}</span>
                  </>)}
                </NavLink>
              </li>
            ))}
          </ul>
        </div>
      ))}
    </nav>
  )
}

/** Phones and tablets: wordmark and the Menu button, sticky at the top. */
function TopBar({ open, onOpen, buttonRef }: { open: boolean; onOpen: () => void; buttonRef: RefObject<HTMLButtonElement | null> }) {
  return (
    <header className="sticky top-0 z-[var(--z-shell)] flex h-14 items-center justify-between gap-3 border-b border-night-rule bg-night px-4 sm:px-6 lg:hidden">
      <Link to="/" aria-label="Zariya home"><Wordmark tone="night" /></Link>
      <button ref={buttonRef} type="button" className="btn btn-secondary btn-sm min-h-11" aria-haspopup="dialog" aria-expanded={open} aria-controls="menu-sheet" onClick={onOpen}>
        <IconMenu size={16} />Menu
      </button>
    </header>
  )
}

/** The navigation sheet below 1024 px: a modal dialog sliding in from the right over a scrim. */
function MenuSheet({ onClose, onNavigate }: { onClose: () => void; onNavigate: () => void }) {
  const sheet = useRef<HTMLDivElement>(null)

  useEffect(() => {
    const el = sheet.current
    const start = el?.querySelector<HTMLElement>('[aria-current="page"]') ?? el?.querySelector<HTMLElement>('button')
    start?.focus()   // the current page's link, so the reader starts where they are
    const body = document.body.style.overflow
    document.body.style.overflow = 'hidden'
    const onKey = (e: KeyboardEvent) => {
      if (e.key === 'Escape') { e.preventDefault(); onClose(); return }
      if (e.key !== 'Tab' || !el) return
      // focus trap: Tab and Shift+Tab wrap inside the sheet
      const items = [...el.querySelectorAll<HTMLElement>('a[href], button:not([disabled])')]
      if (!items.length) return
      const first = items[0], last = items[items.length - 1]
      if (e.shiftKey && document.activeElement === first) { e.preventDefault(); last.focus() }
      else if (!e.shiftKey && document.activeElement === last) { e.preventDefault(); first.focus() }
    }
    // the sidebar takes over from 1024 px: a sheet left open while the window widens closes itself
    const wide = window.matchMedia?.('(min-width: 1024px)')
    const onWide = () => { if (wide?.matches) onNavigate() }
    document.addEventListener('keydown', onKey)
    wide?.addEventListener('change', onWide)
    return () => {
      document.body.style.overflow = body
      document.removeEventListener('keydown', onKey)
      wide?.removeEventListener('change', onWide)
    }
  }, [onClose, onNavigate])

  return (
    <div className="lg:hidden">
      <div aria-hidden className="sheet-scrim fixed inset-0 z-[var(--z-scrim)] bg-scrim" onClick={onClose} />
      <div ref={sheet} id="menu-sheet" role="dialog" aria-modal="true" aria-label="Menu"
        className="sheet-panel fixed inset-y-0 right-0 z-[var(--z-sheet)] flex w-[min(20rem,88vw)] flex-col bg-night text-night-text shadow-[var(--shadow-float)]">
        <div className="flex h-14 shrink-0 items-center justify-between gap-3 border-b border-night-rule px-4">
          <span className="text-sm font-medium text-night-muted">Menu</span>
          <button type="button" className="btn btn-secondary btn-sm min-h-11" onClick={onClose}><IconClose size={16} />Close</button>
        </div>
        <SidebarNav label="Main" className="flex-1 overflow-y-auto px-3 py-4" onNavigate={onNavigate} />
        <div className="border-t border-night-rule px-5 py-4"><LatestObservation onNavigate={onNavigate} /></div>
      </div>
    </div>
  )
}

/** How current the primary source is (rule 5: freshness honesty), at the foot of the sidebar and of the menu sheet. */
function LatestObservation({ onNavigate }: { onNavigate?: () => void }) {
  const q = useDataHealth()
  const amis = q.data?.sources.find((s) => s.source === 'amis')
  return (
    <div>
      <p className="text-label lg:text-label-lg font-medium text-night-muted">Latest AMIS prices</p>
      {amis ? (
        <div className="mt-1.5 flex flex-wrap items-center gap-x-2 gap-y-1.5 lg:block lg:space-y-1.5">
          <p className="num text-sm font-medium text-night-text">{formatDate(amis.latest_observation_date)}</p>
          <FreshnessPill status={amis.status} ageDays={amis.age_days} />
        </div>
      ) : (
        <p className="mt-1.5 text-sm text-night-muted">{q.isError ? 'Status unavailable' : 'Checking…'}</p>
      )}
      <Link to="/data-health" onClick={onNavigate} className="mt-2 inline-block text-label text-pink underline decoration-pink/50 underline-offset-[3px] hover:decoration-pink lg:text-label-lg">Freshness of every source</Link>
    </div>
  )
}

/** App pages end with one quiet line of credits; the full footer is the landing page's. */
function AppFooter() {
  return (
    <footer className="border-t border-border">
      <p className="max-w-[var(--content-max)] px-4 py-5 text-footnote text-muted sm:px-6 lg:px-10 lg:text-footnote-lg">
        Sources:{' '}
        {DATA_CREDITS.map((c, i) => (
          <span key={c.name}>
            <a href={c.url} target="_blank" rel="noreferrer" className="link">{c.name}</a>{i < DATA_CREDITS.length - 1 ? ', ' : '. '}
          </span>
        ))}
        Weather data by Open-Meteo.com (CC BY 4.0). Forecasts are estimates, not observed prices. Not financial advice.
      </p>
    </footer>
  )
}

/** The landing page brings its own header (inside the hero); it shares only the footer. */
export function MarketingLayout() {
  return (
    <div className="flex min-h-dvh flex-col">
      <SkipLink />
      <Outlet />
      <Footer />
    </div>
  )
}

/** The full footer, on the landing page only. */
export function Footer() {
  return (
    <footer className="border-t border-border bg-surface">
      <div className="mx-auto grid max-w-[76rem] gap-8 px-4 py-8 text-sm sm:px-6 md:grid-cols-[minmax(0,1.2fr)_minmax(0,2fr)] lg:px-10">
        <div>
          <Wordmark />
          <p className="mt-2 max-w-sm text-muted">Wholesale mandi prices for Lahore, Faisalabad and Multan, each with its date and source, and forecasts kept apart from what was observed.</p>
        </div>
        <div className="md:self-end">
          <p className="text-xs text-muted">
            Weather data by Open-Meteo.com (CC BY 4.0). Prices are as published by the source, with their date; forecasts are estimates, not observed prices.
            A semester research project, not financial advice.
          </p>
        </div>
      </div>
    </footer>
  )
}
