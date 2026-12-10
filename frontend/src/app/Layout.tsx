import { useState } from 'react'
import { NavLink, Outlet, Link } from 'react-router'
import { DATA_CREDITS } from '../lib/scope'
import { NAV } from './nav'


export function Layout() {
  // Phones and tablets: the links sit behind a Menu button (eight links do not fit on a 390 px screen).
  const [open, setOpen] = useState(false)

  return (
    <div className="flex min-h-dvh flex-col">
      <a href="#main" className="sr-only focus:not-sr-only focus:absolute focus:left-2 focus:top-2 focus:z-10 focus:rounded focus:bg-surface focus:p-2">
        Skip to content
      </a>
      <header className="relative border-b border-border bg-surface">
        <div className="mx-auto flex max-w-6xl items-center justify-between gap-4 px-4 py-2.5">
          <Link to="/" className="flex shrink-0 items-baseline gap-2" aria-label="Zariya home" onClick={() => setOpen(false)}>
            <span className="text-lg font-bold tracking-tight text-text">Zariya</span>
            <span lang="ur" dir="rtl" className="urdu text-base text-muted">ذریعہ</span>
          </Link>
          <button type="button" className="rounded-card border border-border px-3 py-1.5 text-sm font-medium hover:bg-bg lg:hidden"
            aria-expanded={open} aria-controls="main-nav" onClick={() => setOpen((v) => !v)}>
            {open ? 'Close' : 'Menu'}
          </button>
          <nav id="main-nav" aria-label="Main"
            className={`${open ? 'flex' : 'hidden'} absolute inset-x-0 top-full z-20 flex-col gap-0.5 border-b border-border bg-surface p-2 shadow-[0_4px_16px_rgba(24,33,43,0.08)]
              lg:static lg:flex lg:flex-row lg:border-0 lg:p-0 lg:shadow-none`}>
            {NAV.map((n) => (
              <NavLink key={n.to} to={n.to} onClick={() => setOpen(false)}
                className={({ isActive }) => `shrink-0 rounded-md px-3 py-2.5 text-sm transition-colors duration-150 lg:px-2.5 lg:py-1.5 ${isActive ? 'bg-primary-soft font-medium text-primary' : 'text-text hover:bg-bg'}`}>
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
