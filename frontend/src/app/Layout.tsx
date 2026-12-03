import { NavLink, Outlet, Link } from 'react-router'
import { DATA_CREDITS } from '../lib/scope'
import { NAV } from './nav'


export function Layout() {
  return (
    <div className="flex min-h-dvh flex-col">
      <a href="#main" className="sr-only focus:not-sr-only focus:absolute focus:left-2 focus:top-2 focus:z-10 focus:rounded focus:bg-surface focus:p-2">
        Skip to content
      </a>
      <header className="border-b border-border bg-surface">
        <div className="mx-auto flex max-w-6xl items-center gap-4 px-4 py-2">
          <Link to="/" className="flex shrink-0 items-baseline gap-2" aria-label="Zariya home">
            <span className="text-lg font-bold tracking-tight text-primary">Zariya</span>
            <span lang="ur" dir="rtl" className="urdu text-base text-muted">ذریعہ</span>
          </Link>
          <nav aria-label="Main" className="-mx-1 flex min-w-0 flex-1 gap-1 overflow-x-auto">
            {NAV.map((n) => (
              <NavLink key={n.to} to={n.to}
                className={({ isActive }) => `shrink-0 rounded-md px-2.5 py-1.5 text-sm transition-colors duration-150 ${isActive ? 'bg-primary-soft font-medium text-primary' : 'text-text hover:bg-bg'}`}>
                {n.label}
              </NavLink>
            ))}
          </nav>
        </div>
      </header>
      <main id="main" className="mx-auto w-full max-w-6xl flex-1 px-4 py-5 sm:py-8">
        <Outlet />
      </main>
      <Footer />
    </div>
  )
}

export function Footer() {
  return (
    <footer className="border-t border-border bg-surface">
      <div className="mx-auto max-w-6xl px-4 py-4 text-xs text-muted">
        <p className="font-medium text-text">Data sources</p>
        <ul className="mt-1 flex flex-wrap gap-x-4 gap-y-1">
          {DATA_CREDITS.map((c) => (
            <li key={c.name}>
              <a href={c.url} target="_blank" rel="noreferrer" className="underline decoration-border underline-offset-2 hover:text-primary">{c.name}</a> — {c.what}
            </li>
          ))}
        </ul>
        <p className="mt-2">Weather data by Open-Meteo.com (CC BY 4.0). Prices are as published by the source, with their date; forecasts are estimates, not observed prices. A semester research project — not financial advice.</p>
      </div>
    </footer>
  )
}
