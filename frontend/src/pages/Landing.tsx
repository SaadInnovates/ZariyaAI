import { Link } from 'react-router'
import { useDashboard } from '../api/hooks'
import { Wordmark } from '../app/Layout'
import { FieldHero } from '../components/field/FieldHero'
import { PriceHero } from '../components/PriceHero'
import { Loading, Table } from '../components/ui'
import { DATA_CREDITS } from '../lib/scope'

// What each part of the price card means (the card itself is shown beside it, live).
const ANATOMY = [
  { term: 'The price, as published', body: 'The wholesale rate exactly as AMIS Punjab published it, per kg (per dozen where AMIS sells that way). A missing day stays missing; Zariya never fills it in.' },
  { term: 'Where and when', body: 'The source and the day the price was observed, directly under the figure.' },
  { term: 'How fresh it is', body: 'Fresh, Delayed or Stale, with its age in days. An old price is never called today’s rate.' },
  { term: 'What may come next', body: 'The forecast, 1 to 12 weeks ahead, sits in its own dashed amber zone. It appears only when its model has beaten “same as last week” on weeks it never saw.' },
]

// The path of one number, in order.
const STEPS = [
  { title: 'AMIS publishes', body: 'Punjab’s Agriculture Marketing Information Service posts the day’s mandi rates.' },
  { title: 'Zariya collects', body: 'Every day, one request every five seconds, keeping the original page with a fingerprint of its contents.' },
  { title: 'Checked', body: 'Wholesale is never mixed with retail, units stay apart, and one-day spikes that look like typing errors are set aside.' },
  { title: 'Shown with its record', body: 'Each figure carries its source, the day it was observed and how fresh it is.' },
  { title: 'Forecast, if earned', body: 'A forecast is published only when its model beats repeating last week’s price.' },
]

export function Landing() {
  return (
    <>
      <title>Zariya | Mandi prices with their date and source</title>
      <section aria-labelledby="hero-title" className="relative isolate flex flex-col overflow-hidden bg-night text-night-text lg:h-[86dvh] lg:min-h-[40rem] lg:max-h-[52rem]"
        style={{ backgroundImage: 'linear-gradient(180deg, #0a1524 0%, #13223a 38%, #1b2b42 58%, #0c1828 100%)' }}>
        <header className="relative z-20 mx-auto flex w-full max-w-[76rem] items-center justify-between gap-4 px-4 py-4 sm:px-6 lg:px-10 lg:py-6">
          <Link to="/" aria-label="Zariya home"><Wordmark tone="night" /></Link>
          <nav aria-label="Site" className="flex items-center gap-1 text-sm">
            {[['/dashboard', 'Prices'], ['/forecasting', 'Forecasts'], ['/assistant', 'Assistant'], ['/data-health', 'Data health']].map(([to, label]) => (
              <Link key={to} to={to} className="hidden rounded-md px-3 py-2 text-night-muted transition-colors duration-150 hover:text-night-text md:inline-block">{label}</Link>
            ))}
            <Link to="/dashboard" className="btn btn-sm ml-2 bg-night-text text-night hover:bg-white">Open the app</Link>
          </nav>
        </header>

        <div className="pointer-events-none relative z-10 mx-auto w-full max-w-[76rem] px-4 pt-6 sm:px-6 sm:pt-10 lg:px-10 lg:pt-8">
          <h1 id="hero-title" className="display settle max-w-[18ch] text-[2.45rem] font-medium leading-[1.04] sm:text-[3.4rem] lg:text-[3.9rem]">
            The mandi rate, with its date and its source.
          </h1>
          <p className="settle settle-2 mt-5 max-w-[50ch] text-[1.0625rem] leading-relaxed text-night-muted sm:text-lg">
            Zariya <span lang="ur" dir="rtl" className="urdu text-night-text">ذریعہ</span> collects the official AMIS wholesale prices for Lahore,
            Faisalabad and Multan every day. Every number shows the day it was observed and where it came from, and the forecast
            for the coming weeks is always marked as a forecast.
          </p>
          <div className="settle settle-3 pointer-events-auto mt-8 flex flex-wrap gap-3">
            <Link to="/dashboard" className="btn bg-night-text px-5 text-night hover:bg-white">See today’s prices</Link>
            <Link to="/forecasting" className="btn border border-night-rule px-5 text-night-text hover:border-night-muted">How forecasts are checked</Link>
          </div>
        </div>

        <div className="relative mt-2 h-[26rem] sm:h-[32rem] lg:absolute lg:inset-0 lg:mt-0 lg:h-auto">
          <FieldHero />
          {/* scrim on wide screens: solid night behind the headline, intro and buttons, so no furrow line crosses the copy;
              the field shows from just past the text */}
          <div aria-hidden className="pointer-events-none absolute inset-y-0 left-0 hidden w-[72%] bg-[linear-gradient(90deg,var(--color-night)_0%,var(--color-night)_58%,rgb(12_24_40/0.75)_70%,transparent_100%)] lg:block" />
        </div>
      </section>

      <main id="main" className="bg-bg">
        <section aria-labelledby="card-h" className="mx-auto grid max-w-[76rem] gap-10 px-4 py-16 sm:px-6 lg:grid-cols-[minmax(0,1fr)_minmax(0,28rem)] lg:gap-16 lg:px-10 lg:py-24">
          <div>
            <h2 id="card-h" className="display max-w-[20ch] text-[2rem] font-medium leading-tight sm:text-[2.5rem]">Today’s rate, the way Zariya shows it</h2>
            <p className="mt-3 max-w-[56ch] text-muted">
              One commodity, one mandi, one figure: the card a trader checks before leaving for the mandi. Everything you need to trust the number is on the card.
            </p>
            <dl className="mt-8 grid gap-x-10 gap-y-6 sm:grid-cols-2">
              {ANATOMY.map((a) => (
                <div key={a.term} className="border-t border-border-strong pt-3">
                  <dt className="font-semibold">{a.term}</dt>
                  <dd className="mt-1 text-[0.9375rem] text-muted">{a.body}</dd>
                </div>
              ))}
            </dl>
          </div>
          <TodayPreview />
        </section>

        <section aria-labelledby="steps-h" className="border-y border-border bg-surface">
          <div className="mx-auto max-w-[76rem] px-4 py-16 sm:px-6 lg:px-10 lg:py-20">
            <h2 id="steps-h" className="display text-[2rem] font-medium leading-tight sm:text-[2.5rem]">How a price reaches you</h2>
            <ol className="mt-10 grid gap-8 md:grid-cols-5 md:gap-6">
              {STEPS.map((s, i) => (
                <li key={s.title} className="relative">
                  <div className="flex items-center gap-3">
                    <span className="figure flex size-8 shrink-0 items-center justify-center rounded-full border border-border-strong bg-surface text-[0.9375rem] font-semibold text-primary">{i + 1}</span>
                    {i < STEPS.length - 1 && <span aria-hidden className="hidden h-px flex-1 bg-border-strong md:block" />}
                  </div>
                  <h3 className="mt-4 font-semibold">{s.title}</h3>
                  <p className="mt-1 text-[0.9375rem] text-muted">{s.body}</p>
                </li>
              ))}
            </ol>
          </div>
        </section>

        <section aria-labelledby="src-h" className="mx-auto max-w-[76rem] px-4 py-16 sm:px-6 lg:px-10 lg:py-20">
          <div className="grid gap-10 lg:grid-cols-[minmax(0,22rem)_minmax(0,1fr)] lg:gap-16">
            <div>
              <h2 id="src-h" className="display text-[2rem] font-medium leading-tight">Where the data comes from</h2>
              <p className="mt-3 text-muted">Three public sources, each credited wherever its data appears. Weather is used only as an input to the forecasts, never mixed into prices.</p>
              <Link to="/dashboard" className="btn btn-primary mt-6">See today’s prices</Link>
            </div>
            <div className="overflow-x-auto rounded-card border border-border bg-surface px-5 py-2">
              <Table caption="Data sources" head={['Source', 'What', 'How often']} align={['left', 'left', 'right']}
                rows={DATA_CREDITS.map((c) => [
                  <a href={c.url} target="_blank" rel="noreferrer" className="link font-medium">{c.name}</a>,
                  <span className="text-muted">{c.what}</span>, c.often,
                ])} />
            </div>
          </div>
        </section>
      </main>
    </>
  )
}

/** The real dashboard card for one commodity in Lahore (live data, with its own date and source), as a preview.
 *  If the API cannot be reached the landing page simply shows no preview: nothing here is a mock-up. */
function TodayPreview() {
  const q = useDashboard('lahore')
  const items = q.data?.items.filter((i) => i.latest) ?? []
  const item = items.find((i) => i.commodity === 'tomato') ?? items[0]
  if (q.isError || (q.data && !item)) return null
  return (
    <div className="lg:pt-2">
      {item && q.data
        ? <PriceHero item={item} cityName={q.data.city_name_en} />
        : <div className="rounded-hero border border-border bg-surface p-6"><Loading label="Loading today's price" lines={6} /></div>}
      <p className="mt-3 text-sm text-muted">Live from the <Link to="/dashboard" className="link">dashboard</Link>: one of today’s rates in Lahore.</p>
    </div>
  )
}
