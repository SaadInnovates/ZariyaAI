import { Link } from 'react-router'
import { useDashboard } from '../api/hooks'
import { PriceHero } from '../components/PriceHero'
import { Card, Loading, Table } from '../components/ui'
import { DATA_CREDITS } from '../lib/scope'

const POINTS = [
  { title: 'Every price has a date and a source', body: 'Zariya never calls an old price "today\'s rate". Each number shows when AMIS published it and how fresh it is.' },
  { title: 'Forecasts, clearly marked', body: 'The expected weekly average 1, 2 and 4 weeks ahead — shown apart from real prices, and only when a model has proven better than "same as last week".' },
  { title: 'Lahore, Faisalabad, Multan', body: 'Vegetables, fruits, pulses and grains in three Punjab mandis, wherever AMIS publishes them, with years of history to compare.' },
]

export function Landing() {
  return (
    <div className="space-y-10">
      <section className="grid items-center gap-8 pt-2 sm:pt-6 lg:grid-cols-[minmax(0,1fr)_minmax(0,1fr)]">
        <div>
          <p className="text-sm font-medium text-primary">Punjab wholesale prices</p>
          <h1 className="mt-2 text-3xl font-bold tracking-tight sm:text-4xl xl:text-[2.75rem] xl:leading-tight">Know today's wholesale rate — and where it is heading.</h1>
          <p className="mt-3 max-w-xl text-lg text-muted">
            Zariya <span lang="ur" dir="rtl" className="urdu">ذریعہ</span> collects official mandi prices for Lahore, Faisalabad and Multan every
            day, with the date and source on every number, and adds short-term forecasts you can check against the record.
          </p>
          <div className="mt-6 flex flex-wrap gap-3">
            <Link to="/dashboard" className="rounded-card bg-primary px-5 py-2.5 font-medium text-white hover:bg-primary-strong">See today's prices</Link>
            <Link to="/forecasting" className="rounded-card border border-border bg-surface px-5 py-2.5 font-medium hover:bg-bg">View forecasts</Link>
          </div>
        </div>
        <TodayPreview />
      </section>

      <section aria-label="What Zariya does" className="grid gap-4 sm:grid-cols-3">
        {POINTS.map((p) => (
          <Card key={p.title} as="article">
            <h2 className="text-base font-semibold">{p.title}</h2>
            <p className="mt-1 text-sm text-muted">{p.body}</p>
          </Card>
        ))}
      </section>

      <section aria-labelledby="src-h">
        <h2 id="src-h" className="mb-3 text-lg font-semibold">Where the data comes from</h2>
        <Card className="overflow-x-auto !p-2 sm:!p-3">
          <Table caption="Data sources" head={['Source', 'What', 'How often']} align={['left', 'left', 'right']}
            rows={DATA_CREDITS.map((c) => [
              <a href={c.url} target="_blank" rel="noreferrer" className="font-medium text-text hover:text-primary">{c.name}</a>,
              <span className="text-muted">{c.what}</span>, c.often,
            ])} />
        </Card>
      </section>
    </div>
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
    <div>
      {item && q.data ? <PriceHero item={item} cityName={q.data.city_name_en} /> : <Card><Loading label="Loading today's price" lines={5} /></Card>}
      <p className="mt-2 text-xs text-muted">One of today's rates on the <Link to="/dashboard" className="text-primary hover:underline">dashboard</Link>.</p>
    </div>
  )
}
