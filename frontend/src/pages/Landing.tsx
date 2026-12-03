import { Link } from 'react-router'
import { Card } from '../components/ui'
import { DATA_CREDITS } from '../lib/scope'

const POINTS = [
  { title: 'Every price has a date and a source', body: 'Zariya never calls an old price "today\'s rate". Each number shows when AMIS published it and how fresh it is.' },
  { title: 'Forecasts, clearly marked', body: 'The expected weekly average 1, 2 and 4 weeks ahead — shown apart from real prices, and only when a model has proven better than "same as last week".' },
  { title: 'Lahore, Faisalabad, Multan', body: 'Onion, tomato, potato, rice, sugar and wheat in three Punjab cities, wherever AMIS publishes them, with years of history to compare.' },
]

export function Landing() {
  return (
    <div className="space-y-8">
      <section className="pt-2 sm:pt-6">
        <p className="text-sm font-medium uppercase tracking-wide text-primary">Punjab mandi prices</p>
        <h1 className="mt-2 max-w-3xl text-3xl font-bold tracking-tight sm:text-5xl">Know today's wholesale rate — and where it is heading.</h1>
        <p className="mt-3 max-w-2xl text-lg text-muted">
          Zariya <span lang="ur" dir="rtl" className="urdu">ذریعہ</span> collects official wholesale prices every day, shows how fresh they are, and adds short-term forecasts you can check against the record.
        </p>
        <div className="mt-6 flex flex-wrap gap-3">
          <Link to="/dashboard" className="rounded-md bg-primary px-5 py-2.5 font-medium text-white hover:bg-primary-strong">See today's prices</Link>
          <Link to="/forecasting" className="rounded-md border border-border bg-surface px-5 py-2.5 font-medium hover:bg-bg">View forecasts</Link>
        </div>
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
        <h2 id="src-h" className="text-base font-semibold">Where the data comes from</h2>
        <ul className="mt-2 space-y-1 text-sm text-muted">
          {DATA_CREDITS.map((c) => <li key={c.name}><span className="font-medium text-text">{c.name}</span> — {c.what}</li>)}
        </ul>
      </section>
    </div>
  )
}
