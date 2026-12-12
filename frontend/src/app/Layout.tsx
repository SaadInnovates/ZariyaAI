import { useEffect, useState } from 'react'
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

/** The application shell: a grouped sidebar on wide screens; on phones a top bar whose Menu button opens the same
 *  navigation as a sheet (eight links do not fit on a 390 px screen). */
export function Layout() {
  const [open, setOpen] = useState(false)
  useEffect(() => {
    if (!open) return
    const onKey = (e: KeyboardEvent) => { if (e.key === 'Escape') setOpen(false) }
    window.addEventListener('keydown', onKey)
    return () => window.removeEventListener('keydown', onKey)
  }, [open])

  return (
    <div className="min-h-dvh lg:grid lg:grid-cols-[15.5rem_minmax(0,1fr)]">
      <SkipLink />
      {/* the column carries the background and rule full height; the sidebar inside it stays in view */}
      <div className="sticky top-0 z-30 lg:static lg:border-r lg:border-border lg:bg-surface">
      <aside className="border-b border-border bg-surface lg:sticky lg:top-0 lg:flex lg:h-dvh lg:flex-col lg:border-b-0">
        <div className="flex h-14 items-center justify-between gap-3 px-4 lg:h-auto lg:px-5 lg:pt-6 lg:pb-5">
          <Link to="/" aria-label="Zariya home" onClick={() => setOpen(false)}><Wordmark /></Link>
          <button type="button" className="btn btn-secondary btn-sm lg:hidden" aria-expanded={open} aria-controls="main-nav" onClick={() => setOpen((v) => !v)}>
            {open ? <IconClose size={16} /> : <IconMenu size={16} />}{open ? 'Close' : 'Menu'}
          </button>
        </div>
        <nav id="main-nav" aria-label="Main"
          className={`${open ? 'block' : 'hidden'} absolute inset-x-0 top-full max-h-[calc(100dvh-3.5rem)] overflow-y-auto border-b border-border bg-surface px-3 pb-4 shadow-[var(--shadow-float)]
            lg:static lg:block lg:max-h-none lg:flex-1 lg:border-0 lg:px-3 lg:pb-0 lg:shadow-none`}>
          {NAV_GROUPS.map((g) => (
            <div key={g.label} className="pt-3 first:pt-1 lg:pt-5 lg:first:pt-0">
              <p className="px-2.5 pb-1.5 text-xs font-medium text-muted">{g.label}</p>
              <ul className="space-y-0.5">
                {g.items.map((n) => (
                  <li key={n.to}>
                    <NavLink to={n.to} onClick={() => setOpen(false)}
                      className={({ isActive }) => `group flex items-center gap-2.5 rounded-md px-2.5 py-2.5 text-[0.9375rem] transition-colors duration-150 lg:py-1.5 lg:text-sm
                        ${isActive ? 'bg-primary-soft font-medium text-primary' : 'text-text hover:bg-bg'}`}>
                      {({ isActive }) => (<>
                        <n.icon size={18} className={isActive ? 'text-primary' : 'text-faint group-hover:text-muted'} />
                        <span>{n.label}</span>
                      </>)}
                    </NavLink>
                  </li>
                ))}
              </ul>
            </div>
          ))}
        </nav>
        <SourceStatus />
      </aside>
      </div>

      <div className="flex min-w-0 flex-col">
        <main id="main" className="mx-auto w-full max-w-[76rem] flex-1 px-4 pt-5 pb-10 sm:px-6 sm:pt-8 lg:px-10 lg:pt-10">
          <Outlet />
        </main>
        <Footer />
      </div>
    </div>
  )
}

/** How current the primary source is, always in view on wide screens (rule 5: freshness honesty). */
function SourceStatus() {
  const q = useDataHealth()
  const amis = q.data?.sources.find((s) => s.source === 'amis')
  return (
    <div className="hidden border-t border-border px-5 py-4 lg:block">
      <p className="text-xs font-medium text-muted">Latest AMIS prices</p>
      {amis ? (
        <div className="mt-1.5 space-y-1.5">
          <p className="num text-sm font-medium">{formatDate(amis.latest_observation_date)}</p>
          <FreshnessPill status={amis.status} ageDays={amis.age_days} />
        </div>
      ) : (
        <p className="mt-1.5 text-sm text-muted">{q.isError ? 'Status unavailable' : 'Checking…'}</p>
      )}
      <Link to="/data-health" className="link mt-2 inline-block text-xs">Data health</Link>
    </div>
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

export function Footer() {
  return (
    <footer className="border-t border-border bg-surface">
      <div className="mx-auto grid max-w-[76rem] gap-8 px-4 py-8 text-sm sm:px-6 md:grid-cols-[minmax(0,1.2fr)_minmax(0,2fr)] lg:px-10">
        <div>
          <Wordmark />
          <p className="mt-2 max-w-sm text-muted">Wholesale mandi prices for Lahore, Faisalabad and Multan, each with its date and source, and forecasts kept apart from what was observed.</p>
        </div>
        <div>
          <p className="font-medium">Data sources</p>
          <ul className="mt-2 grid gap-x-6 gap-y-2 sm:grid-cols-3">
            {DATA_CREDITS.map((c) => (
              <li key={c.name}>
                <a href={c.url} target="_blank" rel="noreferrer" className="link font-medium">{c.name}</a>
                <span className="block text-xs text-muted">{c.what}</span>
              </li>
            ))}
          </ul>
          <p className="mt-5 text-xs text-muted">
            Weather data by Open-Meteo.com (CC BY 4.0). Prices are as published by the source, with their date; forecasts are estimates, not observed prices.
            A semester research project, not financial advice.
          </p>
        </div>
      </div>
    </footer>
  )
}
