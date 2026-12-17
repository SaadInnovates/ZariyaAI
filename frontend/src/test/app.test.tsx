import { render, screen, waitFor, within } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { describe, expect, it } from 'vitest'
import { NAV } from '../app/nav'
import { CheckboxChip, PriceFigure, Table, Tooltip } from '../components/ui'
import { monthTickLabel, monthTicks, niceAxis } from '../lib/chartAxis'
import { formatAgeDays, formatCount, formatDate, formatDateRange, formatForecast, formatForecastRange, formatPct, formatPrice, formatPriceChange, formatSignedPct, plainNote, unitWord } from '../lib/format'
import { modelLabel, scrubModelNames } from '../lib/brand'
import { recentMoves } from '../lib/forecastText'
import * as F from './fixtures'
import { api, http, HttpResponse, server } from './server'
import { renderApp } from './render'

/** Matches the element whose whole visible text is `t` (PriceFigure sets "Rs" in its own span, so plain getByText
 *  cannot see "Rs 105.50" as one string). The innermost such element only, so there is one match per figure. */
const norm = (x: string | null | undefined) => (x ?? '').replace(/\s+/g, ' ').trim()
const fullText = (t: string) => (_: string, el: Element | null) =>
  !!el && norm(el.textContent) === t && ![...el.children].some((c) => norm(c.textContent) === t)

describe('format', () => {
  it('shows dates unambiguously and changes with an arrow, not colour alone', () => {
    expect(formatDate('2026-12-02')).toBe('2 Dec 2026')
    expect(formatPct(3.43)).toEqual({ text: '▲ +3.4\u202F%', dir: 'up' })
    expect(formatPct(-2)).toEqual({ text: '▼ \u22122.0\u202F%', dir: 'down' })
    expect(formatPct(0.01)).toEqual({ text: '0.0\u202F%', dir: 'flat' })   // flat: no arrow
    expect(formatPct(null).text).toBe('—')
  })

  it('formats observed prices as published and forecasts in whole rupees (redesign §3)', () => {
    expect(formatPrice(70)).toBe('Rs\u00A070.00')   // no-break space: "Rs" never ends a line
    expect(formatForecast(81.68)).toBe('Rs\u00A082')
    expect(formatForecastRange(65.6, 103.2)).toBe('likely Rs\u00A066–103')
    expect(formatForecast(null)).toBe('—')
    expect(formatSignedPct(-17.64)).toBe('\u221217.6\u202F%')
    expect(formatPriceChange(-3.1)).toBe('\u2212Rs\u00A03.10')
    expect(formatCount(12345)).toBe('12,345')
  })

  it('writes date ranges and ages in words, with no ambiguity', () => {
    expect(formatDateRange('2026-12-16', '2026-12-23')).toBe('16–23 Dec 2026')
    expect(formatDateRange('2026-11-28', '2026-12-04')).toBe('28 Nov – 4 Dec 2026')
    expect(formatDateRange('2026-12-28', '2027-01-03')).toBe('28 Dec 2026 – 3 Jan 2027')
    expect(formatAgeDays(0)).toBe('today')
    expect(formatAgeDays(1)).toBe('1 day old')
    expect(formatAgeDays(45)).toBe('45 days old')
    expect(formatAgeDays(220)).toBe('7 months old')
    expect(formatAgeDays(1606)).toBe('4 years old')
  })
})

describe('Dashboard (defining screen)', () => {
  it('shows the price with its source, date and freshness, and says why there is no forecast', async () => {
    renderApp('/dashboard')
    const hero = await screen.findByRole('article')
    expect(within(hero).getByText(fullText('Rs 105.50'))).toBeInTheDocument()
    expect(within(hero).getByText('AMIS')).toBeInTheDocument()
    expect(within(hero).getByText('Observed 2 Dec 2026')).toBeInTheDocument()
    expect(within(hero).getByText(/Fresh · 1 day old/)).toBeInTheDocument()
    expect(within(hero).getByText(/No forecasting model has passed the evaluation gate yet/)).toBeInTheDocument()
    expect(within(hero).getByText('ٹماٹر')).toHaveAttribute('lang', 'ur')
  })

  it('never presents an old price as today\'s', async () => {
    renderApp('/dashboard?commodity=onion')
    const hero = await screen.findByRole('article')
    expect(within(hero).getByText(/Stale · 13 days old/)).toBeInTheDocument()
    expect(within(hero).getByText(/from 20 Nov 2026, not today/)).toBeInTheDocument()
  })

  it('the commodity list shows an old price with its date and status, not a change (review 2026-12-11)', async () => {
    renderApp('/dashboard')
    const list = await screen.findByRole('region', { name: /All commodities in/ })
    const onion = within(list).getByRole('button', { name: /Onion/ })
    expect(within(onion).getByText('from 20 Nov 2026')).toBeInTheDocument()
    expect(within(onion).getByText(/Stale · 13 days old/)).toBeInTheDocument()
    expect(within(list).getByRole('region', { name: 'Not currently published' })).toContainElement(onion)
  })

  it('shows a served forecast as a forecast, with the date of the prices it used', async () => {
    server.use(http.get(api('/dashboard/'), () => HttpResponse.json(F.dashboard(true))))
    renderApp('/dashboard')
    const strip = await screen.findByRole('list', { name: /Forecast of the weekly average price/ })
    expect(within(strip).getByText(fullText('Rs 111'))).toBeInTheDocument()   // a forecast: whole rupees
    expect(within(strip).getByText('In 4 weeks')).toBeInTheDocument()
    expect(screen.getByText(/Forecast of the weekly average, not an observed price/)).toBeInTheDocument()
  })

  it('lists a commodity without data honestly and lets the user pick another', async () => {
    renderApp('/dashboard')
    await screen.findByRole('article')
    expect(screen.getByText('No AMIS data')).toBeInTheDocument()
    await userEvent.click(screen.getByRole('button', { name: /Sugar/ }))
    expect(await screen.findByText(/AMIS publishes no sugar price for Lahore/)).toBeInTheDocument()
  })

  it('shows an error with a retry instead of stale numbers when the API fails', async () => {
    server.use(http.get(api('/dashboard/'), () => HttpResponse.json({ detail: 'database unavailable' }, { status: 503 })))
    renderApp('/dashboard')
    const alert = await screen.findByRole('alert')
    expect(alert).toHaveTextContent('database unavailable')
    expect(within(alert).getByRole('button', { name: 'Try again' })).toBeInTheDocument()
    expect(screen.queryByText(fullText('Rs 105.50'))).not.toBeInTheDocument()
  })
})

describe('Forecasting', () => {
  it('explains that no model is promoted yet', async () => {
    renderApp('/forecasting?commodity=tomato&city=lahore')
    // first lazy page load in the run also compiles the chart library: allow more than the 1 s default
    expect((await screen.findAllByText(/No forecasting model has passed the evaluation gate yet/, {}, { timeout: 15000 })).length).toBeGreaterThan(0)
    expect(screen.getByText(/No model is in production yet/)).toBeInTheDocument()
  })

  it('explains a forecast refused by the per-series check with the recent observed prices (ADR-0015)', async () => {
    const weeks = ['2026-09-16', '2026-09-23', '2026-09-30', '2026-10-07', '2026-10-14', '2026-10-21', '2026-10-28', '2026-11-04',
      '2026-11-11', '2026-11-18', '2026-11-25', '2026-12-02']
    const prices = [200, 200, 200, 204, 204, 204, null, 206, 206, 206, 210, 210]
    server.use(http.get(api('/forecasts/'), () => HttpResponse.json({
      ...F.seriesForecast(false), commodity: 'mash', status: 'unavailable', forecast: null,
      reason: "the model was not better than last week's price for this series in past weeks",
      actual: weeks.map((w, i) => ({ week_end: w, price: prices[i], n_obs: 5 })),
    })))
    renderApp('/forecasting?commodity=tomato&city=lahore')
    expect(await screen.findByText(/not more accurate for this series than simply repeating last week/, {}, { timeout: 15000 })).toBeInTheDocument()
    const note = await screen.findByText((_, el) => el?.tagName === 'P' && /^This price moved little/.test(el.textContent ?? ''))
    expect(note.textContent).toMatch(/last 11 weeks with a price/)   // the empty week is not filled in
    expect(note.textContent).toMatch(/Rs\s200\.00.*Rs\s210\.00/)
    expect(note.textContent).toMatch(/week to 2 Dec 2026/)
  })

  it('says plainly when a refused series did not change at all', async () => {
    server.use(http.get(api('/forecasts/'), () => HttpResponse.json({
      ...F.seriesForecast(false), status: 'unavailable', forecast: null,
      reason: "the model was not better than last week's price for this series in past weeks",
      actual: Array.from({ length: 8 }, (_, i) => ({ week_end: new Date(Date.UTC(2026, 9, 14 + 7 * i)).toISOString().slice(0, 10), price: 370, n_obs: 5 })),
    })))
    renderApp('/forecasting?commodity=tomato&city=lahore')
    const note = await screen.findByText((_, el) => el?.tagName === 'P' && /^This price did not change/.test(el.textContent ?? ''), {}, { timeout: 15000 })
    expect(note.textContent).toMatch(/Rs\s370\.00 per kg in each of the last 8 weeks/)
  })

  it('describes recent moves only from observed weeks, and not from too few', () => {
    const pts = (ps: Array<number | null>) => ps.map((p, i) => ({ week_end: new Date(Date.UTC(2026, 0, 7 + 7 * i)).toISOString().slice(0, 10), price: p }))
    const m = recentMoves(pts([100, 100, 110, 120, 120, 130, 130, 125]))!
    expect([m.low, m.high, m.weeks]).toEqual([100, 130, 8])
    expect(m.changePct).toBeCloseTo(25)
    expect(m.spreadPct).toBeCloseTo(30)
    // only the last 12 weeks count
    expect(recentMoves(pts([50, ...Array(12).fill(100)]))!.low).toBe(100)
    expect(recentMoves(pts([100, null, null, 100, 101]))).toBeNull()
  })

  it('shows forecast points and the model accuracy when served', async () => {
    server.use(http.get(api('/forecasts/'), () => HttpResponse.json(F.seriesForecast(true))))
    renderApp('/forecasting?commodity=tomato&city=lahore')
    expect(await screen.findByText(fullText('Rs 114'))).toBeInTheDocument()
    expect(screen.getByText('0.81')).toBeInTheDocument()
    await userEvent.click(screen.getAllByRole('button', { name: 'Show as table' })[0])
    expect(screen.getByRole('table', { name: 'Actual and forecast' })).toBeInTheDocument()
  })

  it('lists only forecast-enabled commodities in the picker (ADR-0015)', async () => {
    renderApp('/forecasting?commodity=tomato&city=lahore')
    const picker = await screen.findByRole('combobox', { name: /Commodity/ })
    await waitFor(() => expect(within(picker).getByRole('option', { name: 'Okra (lady finger)' })).toBeInTheDocument())
    expect(within(picker).queryByRole('option', { name: /Chicken/ })).toBeNull()
  })

  it('shows out-of-season series with their months, and filters the series table', async () => {
    server.use(http.get(api('/forecasts/overview/'), () => HttpResponse.json(F.overviewAll)))
    renderApp('/forecasting?commodity=tomato&city=lahore')
    const table = await screen.findByRole('table', { name: 'Forecast status per series' }, { timeout: 15000 })
    expect(within(table).getByText('Out of season')).toBeInTheDocument()
    expect(within(table).getByText(/AMIS usually publishes it Feb–Nov/)).toBeInTheDocument()
    expect(screen.getByText(/1 of 3 series forecast now/)).toBeInTheDocument()
    await userEvent.click(screen.getByRole('radio', { name: 'Forecast shown' }))
    expect(screen.getByText('1 of 3 series')).toBeInTheDocument()
    await userEvent.click(screen.getByRole('radio', { name: 'All' , checked: false }))
    await userEvent.type(screen.getByRole('searchbox', { name: /Search/ }), 'okra')
    expect(within(screen.getByRole('table', { name: 'Forecast status per series' })).queryByText('Sugar')).toBeNull()
  })

  it('marks horizons that are not forecast with a dash and says why', async () => {
    const partial = { ...F.forecastBlock, points: F.forecastBlock.points.filter((p) => p.horizon !== 4), warnings: ['h4_out_of_season'] }
    server.use(http.get(api('/forecasts/'), () => HttpResponse.json({ ...F.seriesForecast(true), forecast: partial })))
    renderApp('/forecasting?commodity=tomato&city=lahore')
    const near = await screen.findByRole('list', { name: 'Forecast of the weekly average price' })
    expect(within(near).getAllByText('not forecast')).toHaveLength(1)          // only the 4-week column
    expect(screen.getByRole('list', { name: 'Forecast further ahead' })).toBeInTheDocument()
    expect(screen.getByText(/No 4-week forecast: it falls outside the months AMIS usually publishes/)).toBeInTheDocument()
  })
})

describe('Data health', () => {
  it('reports a down ML service without breaking the page', async () => {
    server.use(http.get(api('/health/'), () => HttpResponse.json(F.health(true))))
    renderApp('/data-health')
    expect(await screen.findByText(/ML service unavailable — pages show the last stored forecasts/)).toBeInTheDocument()
    expect(screen.getByText('No runs recorded yet')).toBeInTheDocument()
    expect(screen.getByText('No weather data yet')).toBeInTheDocument()
  })
})

describe('Navigation and placeholders', () => {
  it('has all main pages in the navigation', async () => {
    renderApp('/dashboard')
    const nav = await screen.findByRole('navigation', { name: 'Main' })
    for (const n of NAV) expect(within(nav).getByRole('link', { name: n.label })).toHaveAttribute('href', n.to)
    expect(screen.getByText(/Weather data by Open-Meteo.com \(CC BY 4.0\)/)).toBeInTheDocument()
  })

  it('unknown paths show a not-found message', async () => {
    renderApp('/nope')
    await waitFor(() => expect(screen.getByText('This page does not exist')).toBeInTheDocument())
  })
})

describe('Stitch redesign (2026-12-10)', () => {
  it('phones get a Menu button that opens and closes the main navigation', async () => {
    renderApp('/dashboard')
    const button = await screen.findByRole('button', { name: 'Menu' })
    expect(button).toHaveAttribute('aria-expanded', 'false')
    await userEvent.click(button)
    expect(button).toHaveAttribute('aria-expanded', 'true')
    const sheet = screen.getByRole('dialog', { name: 'Menu' })
    for (const n of NAV) expect(within(sheet).getByRole('link', { name: n.label })).toHaveAttribute('href', n.to)   // incl. Movers, Market report
    // Esc closes it and gives focus back to the Menu button
    await userEvent.keyboard('{Escape}')
    expect(screen.queryByRole('dialog', { name: 'Menu' })).not.toBeInTheDocument()
    expect(button).toHaveFocus()
    // following a link closes it too
    await userEvent.click(button)
    await userEvent.click(within(screen.getByRole('dialog', { name: 'Menu' })).getByRole('link', { name: 'Explorer' }))
    expect(await screen.findByRole('button', { name: 'Menu' })).toHaveAttribute('aria-expanded', 'false')
    expect(screen.queryByRole('dialog', { name: 'Menu' })).not.toBeInTheDocument()
  })

  it('app pages end with one line of credits, and the forecast caveat', async () => {
    renderApp('/dashboard')
    expect(await screen.findByText(/Forecasts are estimates, not observed prices. Not financial advice./)).toBeInTheDocument()
  })

  it('the landing page previews a real dashboard price, with its source and date', async () => {
    renderApp('/')
    const card = await screen.findByRole('article', { name: 'Tomato' })
    expect(within(card).getByText(fullText('Rs 105.50'))).toBeInTheDocument()
    expect(within(card).getByText('Observed 2 Dec 2026')).toBeInTheDocument()
  })

  it('the landing page shows no preview at all when prices cannot be loaded', async () => {
    server.use(http.get(api('/dashboard/'), () => HttpResponse.json({ detail: 'database unavailable' }, { status: 503 })))
    renderApp('/')
    expect(await screen.findByText('Where the data comes from')).toBeInTheDocument()
    await waitFor(() => expect(screen.queryByText(/Loading today's price/)).not.toBeInTheDocument())
    expect(screen.queryByRole('article', { name: 'Tomato' })).not.toBeInTheDocument()
  })

  it('data health lists the series that are behind first, and can hide the fresh ones', async () => {
    const row = (commodity: string, status: string, age: number) =>
      ({ source: 'amis', commodity, market: 'lahore_amis', price_type: 'wholesale', latest_observation_date: '2026-12-01', age_days: age, status })
    server.use(http.get(api('/health/data/'), () => HttpResponse.json({
      sources: [{ source: 'amis', status: 'fresh', age_days: 1, latest_observation_date: '2026-12-02' }],
      series: [row('onion', 'fresh', 0), row('garlic', 'stale', 12), row('tomato', 'delayed', 3)],
    })))
    renderApp('/data-health')
    const table = await screen.findByRole('table', { name: 'Series freshness' })
    const names = () => within(table).getAllByRole('row').slice(1).map((r) => within(r).getAllByRole('cell')[0].textContent)
    expect(names()).toEqual(['Garlic', 'Tomato', 'Onion'])
    await userEvent.click(screen.getByRole('checkbox', { name: 'Only series that are behind' }))
    expect(names()).toEqual(['Garlic', 'Tomato'])
  })
})

describe('AI market analyst (Sprint 6)', () => {
  it('says plainly when no AI model is connected, and keeps observed prices apart from forecasts', async () => {
    renderApp('/assistant')
    expect(await screen.findByTestId('assistant-mode')).toHaveTextContent(/Automatic mode: no AI model is connected/)
    await userEvent.type(screen.getByLabelText('Your question'), 'tomato price in Lahore')
    await userEvent.click(screen.getByRole('button', { name: 'Ask' }))
    expect(await screen.findByText(/Tomato in Lahore: Rs 105.50 per kg/)).toBeInTheDocument()
    const observed = screen.getByRole('region', { name: 'Observed prices' })
    expect(within(observed).getByText(fullText('Rs 105.50'))).toBeInTheDocument()
    expect(within(observed).getByText('Observed 2 Dec 2026')).toBeInTheDocument()
    expect(within(observed).getByText(/Fresh · 1 day old/)).toBeInTheDocument()
    const forecast = screen.getByRole('region', { name: 'Forecasts' })
    expect(within(forecast).getByText(/an estimate, not an observed price/)).toBeInTheDocument()
    expect(within(forecast).getByText(fullText('Rs 98'))).toBeInTheDocument()
    expect(within(observed).queryByText(fullText('Rs 98'))).not.toBeInTheDocument()
    expect(screen.getByText(/every number checked against the data/)).toBeInTheDocument()
  })

  it('sends the chosen language and shows an Urdu answer right-to-left', async () => {
    let sent: unknown
    server.use(http.post(api('/assistant/query/'), async ({ request }) => {
      sent = await request.json()
      return HttpResponse.json(F.assistantAnswerUrdu)
    }))
    renderApp('/assistant')
    await userEvent.click(await screen.findByRole('radio', { name: 'اردو' }))
    await userEvent.type(screen.getByLabelText('Your question'), 'tomato lahore')
    await userEvent.click(screen.getByRole('button', { name: 'Ask' }))
    const p = await screen.findByText(/لاہور میں ٹماٹر/)
    expect(p).toHaveAttribute('dir', 'rtl')
    expect(p).toHaveAttribute('lang', 'ur')
    expect(sent).toEqual({ query: 'tomato lahore', language: 'ur' })
  })

  it('explains the rate limit instead of failing silently', async () => {
    server.use(http.post(api('/assistant/query/'), () => HttpResponse.json({ detail: 'Request was throttled.' }, { status: 429 })))
    renderApp('/assistant')
    await userEvent.click(await screen.findByRole('button', { name: 'How fresh is the AMIS data?' }))
    expect(await screen.findByText(/Too many questions in a short time/)).toBeInTheDocument()
    expect(screen.getByRole('button', { name: 'Try again' })).toBeInTheDocument()
  })
})

describe('Product identity (2026-12-12): no model or provider names in the interface', () => {
  it('rewrites model and provider identifiers in free text, and leaves ordinary words alone', () => {
    expect(scrubModelNames('model chronos3_small; from prices up to 2 Dec 2026')).toBe('the Zariya forecast model; from prices up to 2 Dec 2026')
    expect(scrubModelNames('Answered by groq:openai/gpt-oss-120b')).toBe('Answered by the Zariya Assistant')
    expect(scrubModelNames('xgb_from2008 v2026-12-04_abc')).toBe('the Zariya forecast model')
    expect(scrubModelNames('Onion and tomato together in Lahore')).toBe('Onion and tomato together in Lahore')
    // inside right-to-left Urdu an English phrase scrambles the reading order (live 2026-12-17)
    expect(scrubModelNames('ماڈل chronos3_small_ens 2026-12-12_2bad52a5 سے')).toBe('ذریعہ کا پیشگوئی ماڈل سے')
    expect(scrubModelNames('ماڈل: chronos3_small ورژن')).toBe('ذریعہ کا پیشگوئی ماڈل ورژن')
    expect(modelLabel({ version: '2026-12-04_be016995' })).toBe('Zariya forecast model, release of 4 Dec 2026')
  })

  it('the assistant names neither the model nor the provider when an AI model is connected', async () => {
    server.use(http.get(api('/assistant/status/'), () => HttpResponse.json(F.assistantStatus(true))))
    server.use(http.post(api('/assistant/query/'), () => HttpResponse.json({ ...F.assistantAnswer, mode: 'llm', model: 'groq:test-model' })))
    renderApp('/assistant')
    expect(await screen.findByTestId('assistant-mode')).toHaveTextContent(/Zariya Assistant/)
    await userEvent.type(screen.getByLabelText('Your question'), 'tomato price in Lahore')
    await userEvent.click(screen.getByRole('button', { name: 'Ask' }))
    await screen.findByText(/Written by the Zariya Assistant/)
    expect(document.body.textContent).not.toMatch(/groq|test-model|chronos/i)
  })

  it('forecasts are credited to the Zariya forecast model, not an internal model name', async () => {
    server.use(http.get(api('/dashboard/'), () => HttpResponse.json(F.dashboard(true))))
    renderApp('/dashboard')
    await screen.findByRole('list', { name: /Forecast of the weekly average price/ })
    expect(screen.getByText(/by the Zariya forecast model/)).toBeInTheDocument()
    expect(document.body.textContent).not.toMatch(/test_model/)
  })
})

describe('Landing price field', () => {
  it('says plainly when the field has no prices to draw (no WebGL in tests: the static fallback is used)', async () => {
    renderApp('/')
    expect(await screen.findByText(/the field is flat/)).toBeInTheDocument()
  })
})

describe('Segmented control', () => {
  it('moves the selection with the arrow keys', async () => {
    renderApp('/dashboard')
    const lahore = await screen.findByRole('radio', { name: 'Lahore' })
    lahore.focus()
    await userEvent.keyboard('{ArrowRight}')
    expect(screen.getByRole('radio', { name: 'Faisalabad' })).toHaveAttribute('aria-checked', 'true')
    expect(screen.getByRole('radio', { name: 'Faisalabad' })).toHaveFocus()
  })
})

describe('Detailed analysis (2026-12-12)', () => {
  it('movers ranks rises and falls, and never counts a stale series as a move', async () => {
    renderApp('/movers?city=lahore')
    const rises = await screen.findByRole('region', { name: /Biggest rises, past week/ })
    expect(within(rises).getByText('Tomato')).toBeInTheDocument()
    expect(within(rises).queryByText('Wheat')).not.toBeInTheDocument()           // stale: +30 % ignored
    const falls = screen.getByRole('region', { name: /Biggest falls, past week/ })
    expect(within(falls).getByText('Onion')).toBeInTheDocument()
    const all = screen.getByRole('region', { name: /All commodities/ })
    expect(within(all).getByText('Wheat')).toBeInTheDocument()                    // still listed, with its freshness
    expect(within(all).getByText(/Stale/i)).toBeInTheDocument()
  })

  it('analytics puts today\'s price in its historical context', async () => {
    renderApp('/analytics?commodity=tomato&city=lahore')
    expect(await screen.findByText('Higher than 72 %')).toBeInTheDocument()
    expect(screen.getByText('2nd dearest of 3 years')).toBeInTheDocument()
    expect(screen.getByText('Bigger swings than usual')).toBeInTheDocument()
    expect(screen.getByRole('heading', { name: 'Dec in every year' })).toBeInTheDocument()
    expect(screen.getByRole('table', { name: 'Average price by year and month' })).toBeInTheDocument()
  })
})

describe('Market report (2026-12-12)', () => {
  it('shows the crop calendar, storage returns, normal weekly range and the city that pays most', async () => {
    renderApp('/report?commodity=tomato&city=lahore')
    expect(await screen.findByRole('table', { name: 'Seasonal index by commodity and month' })).toBeInTheDocument()
    expect(screen.getByText('104 pts')).toBeInTheDocument()                    // tomato swing
    expect(await screen.findByText('Apr (historically)')).toBeInTheDocument()  // best month to buy for 3 months of storage
    expect(screen.getByText('−19 % to +21 %')).toBeInTheDocument()             // 9 in 10 weeks
    expect(screen.getAllByText('Multan').length).toBeGreaterThan(0)          // the city line and its legend
    expect(screen.getAllByText(/Lahore/).length).toBeGreaterThan(0)
    expect(screen.getByText(/not counted. Not financial advice/)).toBeInTheDocument()
  })
})

describe('Per-series accuracy (2026-12-12)', () => {
  it('the model card explains this series\' own check, per horizon, in words', async () => {
    const fc = F.seriesForecast(true)
    const model = { ...fc.forecast!.model!, series_metrics: { '1': { mase: 0.77, n: 205 }, '2': { mase: 0.9, n: 204 }, '4': { mase: 1.05, n: 202 } }, series_evaluated: 119, series_min_checks: 20 }
    server.use(http.get(api('/forecasts/'), () => HttpResponse.json({ ...fc, forecast: { ...fc.forecast!, model } })))
    renderApp('/forecasting?commodity=tomato&city=lahore')
    expect(await screen.findByText(/Tested on Tomato, Lahore/)).toBeInTheDocument()
    expect(screen.getByText('23 % smaller')).toBeInTheDocument()
    expect(screen.getByText(/Not better than last week's price here \(error 5 % larger\)/)).toBeInTheDocument()
    const card = screen.getByRole('region', { name: 'The forecasting model' })
    expect(within(card).getAllByText('Shown')).toHaveLength(2)
    expect(within(card).getAllByText('Not shown')).toHaveLength(3)            // 4 weeks (worse) + 8 / 12 (no metrics here)
  })
})

describe('80 % range (2026-12-12)', () => {
  it('each forecast shows its likely range and how often such ranges held', async () => {
    const fc = F.seriesForecast(true)
    const block = fc.forecast!
    const forecast = {
      ...block,
      model: { ...block.model!, interval_coverage: { level: 0.8, by_horizon: { '1': 0.822, '2': 0.81, '4': 0.812 } } },
      points: block.points.map((p) => ({ ...p, lower: p.yhat - 5.4, upper: p.yhat + 7.2 })),
    }
    server.use(http.get(api('/forecasts/'), () => HttpResponse.json({ ...fc, forecast })))
    renderApp('/forecasting?commodity=tomato&city=lahore')
    expect(await screen.findByText(fullText('likely Rs 106–118'))).toBeInTheDocument()       // 111.1 - 5.4 .. 111.1 + 7.2
    expect(screen.getByText(/in past tests it did 81–82 % of the time/)).toBeInTheDocument()
  })

  it('models without a range show only the number', async () => {
    renderApp('/forecasting?commodity=tomato&city=lahore')
    await screen.findByText('All forecast series')
    expect(screen.queryByText(/^likely /)).not.toBeInTheDocument()
  })
})

describe('STL decomposition (2026-12-12)', () => {
  it('analytics explains trend, season and the rest in words', async () => {
    renderApp('/analytics?commodity=tomato&city=lahore')
    expect(await screen.findByText('71 % · strong')).toBeInTheDocument()
    expect(screen.getByText('64 % · strong')).toBeInTheDocument()
    expect(screen.getByText(fullText('Rs 82'))).toBeInTheDocument()
    expect(screen.getByText(/2 weeks without a price were bridged/)).toBeInTheDocument()
  })

  it('says plainly when a series cannot be split', async () => {
    server.use(http.get(api('/analytics/decomposition/'), () => HttpResponse.json({ ...F.decomposition, ok: false, points: [], note: 'needs 104 weeks of prices without a gap longer than 2 weeks; the latest such stretch has 30' })))
    renderApp('/analytics?commodity=okra&city=faisalabad')
    expect(await screen.findByText('Not enough continuous weekly prices to split this series')).toBeInTheDocument()
  })
})

describe('Primitives (redesign phase 3)', () => {
  it('a tooltip opens on keyboard focus and on tap, and Esc closes it', async () => {
    render(<Tooltip label="80 % range">likely</Tooltip>)
    const trigger = screen.getByRole('button', { name: 'likely' })
    await userEvent.tab()
    expect(trigger).toHaveFocus()
    expect(screen.getByRole('tooltip')).toHaveTextContent('80 % range')
    await userEvent.keyboard('{Escape}')
    expect(screen.queryByRole('tooltip')).not.toBeInTheDocument()
    await userEvent.click(trigger)   // a tap on a phone
    expect(screen.getByRole('tooltip')).toBeInTheDocument()
  })

  it('a checkbox chip is a real checkbox', async () => {
    const seen: boolean[] = []
    render(<CheckboxChip checked={false} onChange={(v) => seen.push(v)}>Only series that are behind</CheckboxChip>)
    await userEvent.click(screen.getByRole('checkbox', { name: 'Only series that are behind' }))
    expect(seen).toEqual([true])
  })

  it('a price figure keeps "Rs" with its digits; a forecast is whole rupees; a missing price is a dash', () => {
    render(<><PriceFigure value={70} /><PriceFigure value={81.68} kind="forecast" /><PriceFigure value={null} /></>)
    expect(screen.getByText(fullText('Rs 70.00'))).toBeInTheDocument()
    expect(screen.getByText(fullText('Rs 82'))).toHaveClass('text-forecast-text')
    expect(screen.getByText('—')).toBeInTheDocument()
  })
})

describe('Tables and charts (redesign phase 4)', () => {
  it('value axes use 4-6 round ticks that enclose the data', () => {
    expect(niceAxis([37.2, 118.9])).toEqual({ domain: [25, 125], ticks: [25, 50, 75, 100, 125] })
    expect(niceAxis([0.4, 2.2], { zero: true }).ticks).toEqual([0, 1, 2, 3])
  })

  it('date ticks open a month and read "Jan 2026" at the turn of the year', () => {
    const weeks = Array.from({ length: 60 }, (_, i) => new Date(Date.UTC(2025, 9, 1) + i * 7 * 86_400_000).toISOString().slice(0, 10))
    const ticks = monthTicks(weeks)
    expect(ticks.length).toBeLessThanOrEqual(6)
    expect(ticks.every((t) => Number(t.slice(8, 10)) <= 7)).toBe(true)   // the first week of a month
    expect(ticks.map(monthTickLabel(ticks))).toContain('Jan 2026')
  })

  it('a wide table becomes stacked rows on a phone', () => {
    const mm = window.matchMedia
    window.matchMedia = ((q: string) => ({ matches: q.includes('max-width'), media: q, addEventListener() {}, removeEventListener() {} })) as unknown as typeof window.matchMedia
    try {
      render(<Table stack caption="Movers" head={['Commodity', 'Latest', 'Week']} rows={[['Tomato', 'Rs 70.00', '−17.6 %']]} />)
      expect(screen.queryByRole('table')).not.toBeInTheDocument()
      const list = screen.getByRole('list', { name: 'Movers' })
      expect(within(list).getByText('Latest')).toBeInTheDocument()
      expect(within(list).getByText('Rs 70.00')).toBeInTheDocument()
    } finally { window.matchMedia = mm }
  })

  it('a long table shows its first rows and a "Show all" button, never a box that cuts rows off', async () => {
    render(<Table limit={2} head={['Week']} rows={[['a'], ['b'], ['c']]} />)
    expect(screen.queryByText('c')).not.toBeInTheDocument()
    await userEvent.click(screen.getByRole('button', { name: 'Show all 3' }))
    expect(screen.getByText('c')).toBeInTheDocument()
  })
})

describe('Plain notes (redesign phase 5)', () => {
  it('turns server shorthand into words', () => {
    expect(plainNote('weekly mean (W-WED) of observed days')).toBe('weekly mean (weeks ending Wednesday) of observed days')
    expect(plainNote('isolated spikes excluded; empty periods have price null')).toBe('isolated spikes excluded; empty periods stay empty')
    expect(plainNote('STL (statsmodels, robust, period 52 weeks)')).toBe('STL (robust, period 52 weeks)')
  })
})

describe('Compare lists only series that have prices', () => {
  it('hides commodities without a recent price in the city and disables cities without the commodity', async () => {
    // tomato everywhere and onion in Lahore are recent; sugar's last Lahore price is old; okra has no series at all
    const row = (commodity: string, market: string, date: string) =>
      ({ source: 'amis', commodity, market, price_type: 'wholesale', latest_observation_date: date, age_days: 1, status: 'fresh' })
    server.use(
      http.get(api('/analytics/compare/'), () => HttpResponse.json({ detail: 'not in this test' }, { status: 404 })),
      http.get(api('/health/data/'), () => HttpResponse.json({ sources: [], series: [
        row('tomato', 'lahore_amis', '2026-12-02'), row('tomato', 'multan_amis', '2026-12-02'), row('tomato', 'faisalabad_amis', '2026-12-02'),
        row('onion', 'lahore_amis', '2026-11-20'), row('sugar', 'lahore_amis', '2022-07-20'), row('banana', 'lahore_amis', '2026-12-02'),
      ] })),
      http.get(api('/commodities/'), () => HttpResponse.json([...F.commodities,
        { code: 'banana', name_en: 'Banana', name_ur: 'کیلا', category: 'fruit', default_unit: 'pkr_per_dozen', forecast_enabled: true, group: 'perishable' }])),
    )
    renderApp('/compare')
    const user = userEvent.setup()
    // one commodity, several cities: sugar has no Lahore price in the fixture dashboards, so every city is disabled
    await screen.findByRole('option', { name: 'Sugar' })
    await user.selectOptions(screen.getByRole('combobox'), 'sugar')
    const lahore = await screen.findByRole('checkbox', { name: /Lahore/ })
    await waitFor(() => expect(lahore).toBeDisabled())
    expect(screen.getAllByText(/no price in 2 years/).length).toBe(3)
    // one city, several commodities: only tomato and onion have a price; sugar and okra are left out and counted
    await user.click(screen.getByRole('radio', { name: 'One city, several commodities' }))
    expect(await screen.findByRole('checkbox', { name: /Tomato/ })).toBeInTheDocument()
    expect(screen.getByRole('checkbox', { name: /Onion/ })).toBeInTheDocument()
    expect(screen.queryByRole('checkbox', { name: /Sugar/ })).not.toBeInTheDocument()
    expect(screen.getByText(/2 more commodities have no AMIS price in Lahore in the last two years/)).toBeInTheDocument()
    // banana is priced per dozen, so it cannot join the per-kg picks
    expect(screen.getByRole('checkbox', { name: /Banana/ })).toBeDisabled()
    expect(screen.getByText(/priced per dozen/)).toBeInTheDocument()
  })

  it('names the unit a price is for', () => {
    expect(unitWord('pkr_per_kg')).toBe('kg')
    expect(unitWord('pkr_per_dozen')).toBe('dozen')
    expect(unitWord(null)).toBe('kg')
  })
})

describe('Prices name their own unit', () => {
  it('a per-dozen price reads "per dozen" on the card and "/dozen" in the list', async () => {
    const d = F.dashboard(false)
    d.items = d.items.map((i) => (i.commodity === 'tomato' ? { ...i, unit: 'pkr_per_dozen' } : i))
    server.use(http.get(api('/dashboard/'), () => HttpResponse.json(d)))
    renderApp('/dashboard')
    expect(await screen.findByText('per dozen')).toBeInTheDocument()
    expect(screen.getAllByText('/dozen').length).toBeGreaterThan(0)
    expect(screen.queryByText('per kg')).not.toBeInTheDocument()
  })
})
