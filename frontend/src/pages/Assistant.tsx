import { useEffect, useRef, useState, type FormEvent } from 'react'
import { useAskAssistant, useAssistantStatus } from '../api/hooks'
import type { AssistantAnswer, AssistantFact } from '../api/types'
import { Card, ErrorState, FreshnessPill, PageHeader, Segmented } from '../components/ui'
import { formatDate, formatPrice } from '../lib/format'

type Lang = 'auto' | 'en' | 'ur'
interface Turn { id: number; question: string; answer?: AssistantAnswer; error?: unknown }

// Example wording only (the analyst resolves names against the catalog; nothing here is data).
const EXAMPLES = [
  'What is the tomato price in Lahore?',
  'Compare onion prices in Lahore, Faisalabad and Multan',
  'Forecast for potato in Multan',
  'لاہور میں پیاز کی قیمت کیا ہے؟',
  'How fresh is the AMIS data?',
]

/** AI market analyst: every number comes from Zariya's own services (checked server-side), with date and source;
 *  forecasts are shown apart from observed prices. Without an LLM key the server answers from templates and says so. */
export function Assistant() {
  const status = useAssistantStatus()
  const ask = useAskAssistant()
  const [query, setQuery] = useState('')
  const [lang, setLang] = useState<Lang>('auto')
  const [turns, setTurns] = useState<Turn[]>([])
  const next = useRef(1)
  const bottom = useRef<HTMLDivElement>(null)

  useEffect(() => { bottom.current?.scrollIntoView?.({ block: 'nearest' }) }, [turns])

  const submit = (text: string) => {
    const q = text.trim()
    if (q.length < 2 || ask.isPending) return
    const id = next.current++
    setTurns((t) => [...t, { id, question: q }])
    setQuery('')
    ask.mutate({ query: q, ...(lang === 'auto' ? {} : { language: lang }) }, {
      onSuccess: (answer) => setTurns((t) => t.map((x) => (x.id === id ? { ...x, answer } : x))),
      onError: (error) => setTurns((t) => t.map((x) => (x.id === id ? { ...x, error } : x))),
    })
  }
  const onSubmit = (e: FormEvent) => { e.preventDefault(); submit(query) }

  return (
    <div>
      <PageHeader title="AI market analyst" intro="Ask about mandi prices, trends, forecasts and data freshness, in English or Urdu. Answers use only Zariya's own data." />

      {status.data && (
        <p className="mb-4 text-sm text-muted" data-testid="assistant-mode">
          {status.data.llm_configured
            ? <>Answers are written by an AI model ({status.data.model}); every number in them is checked against Zariya's data before it is shown.</>
            : <>Automatic mode: no AI model is connected, so answers are short summaries built directly from Zariya's data.</>}
        </p>
      )}

      <div className="space-y-4" aria-live="polite">
        {turns.length === 0 && (
          <Card>
            <p className="font-medium">Try a question</p>
            <ul className="mt-3 flex flex-wrap gap-2">
              {EXAMPLES.map((e) => (
                <li key={e}>
                  <button type="button" onClick={() => submit(e)} dir="auto"
                    className="rounded-full border border-border bg-bg px-3 py-1.5 text-sm hover:border-primary hover:text-primary">
                    {e}
                  </button>
                </li>
              ))}
            </ul>
          </Card>
        )}
        {turns.map((t) => <TurnView key={t.id} turn={t} onRetry={() => submit(t.question)} />)}
        <div ref={bottom} />
      </div>

      <form onSubmit={onSubmit} className="sticky bottom-0 mt-4 rounded-card border border-border bg-surface p-3 sm:p-4">
        <label htmlFor="assistant-q" className="text-sm font-medium">Your question</label>
        <div className="mt-2 flex flex-col gap-2 sm:flex-row">
          <input id="assistant-q" type="text" dir="auto" value={query} maxLength={500} autoComplete="off"
            onChange={(e) => setQuery(e.target.value)} placeholder="e.g. tomato price in Lahore"
            className="min-w-0 flex-1 rounded-md border border-border bg-surface px-3 py-2" />
          <button type="submit" disabled={ask.isPending || query.trim().length < 2}
            className="rounded-md bg-primary px-4 py-2 font-medium text-white hover:bg-primary-strong disabled:opacity-50">
            {ask.isPending ? 'Answering…' : 'Ask'}
          </button>
        </div>
        <div className="mt-3">
          <Segmented label="Answer language" value={lang} onChange={setLang}
            options={[{ value: 'auto', label: 'Same as question' }, { value: 'en', label: 'English' }, { value: 'ur', label: 'اردو' }]} />
        </div>
      </form>
    </div>
  )
}

function TurnView({ turn, onRetry }: { turn: Turn; onRetry: () => void }) {
  const a = turn.answer
  return (
    <article className="space-y-2" aria-label={`Question: ${turn.question}`}>
      <p dir="auto" className="ml-auto w-fit max-w-[85%] rounded-card bg-primary-soft px-4 py-2">{turn.question}</p>
      {!a && !turn.error && <Card><p className="text-sm text-muted">Looking this up…</p></Card>}
      {turn.error !== undefined && <ErrorState error={turn.error} onRetry={onRetry} />}
      {a && (
        <Card>
          <p lang={a.language} dir={a.language === 'ur' ? 'rtl' : 'ltr'} className={`whitespace-pre-line ${a.language === 'ur' ? 'urdu text-lg' : ''}`}>{a.text}</p>
          <Facts facts={a.facts} />
          <p className="mt-4 text-xs text-muted">{footer(a)}</p>
          {a.tools_used.length > 0 && (
            <details className="mt-2 text-xs text-muted">
              <summary className="cursor-pointer">Data used</summary>
              <ul className="mt-1 list-disc pl-5">
                {a.tools_used.map((c, i) => <li key={i}><code>{c.name}</code> {Object.entries(c.args).filter(([, v]) => v !== null && v !== undefined).map(([k, v]) => `${k}=${Array.isArray(v) ? v.join(',') : String(v)}`).join(' · ')}</li>)}
              </ul>
            </details>
          )}
        </Card>
      )}
    </article>
  )
}

function footer(a: AssistantAnswer): string {
  if (a.mode === 'clarify') return 'The assistant needs a little more detail to answer.'
  if (a.mode === 'error') return 'Something went wrong; no data was shown.'
  const who = a.mode === 'llm' ? `Written by ${a.model}` : 'Automatic summary from Zariya data'
  const check = a.numbers_verified ? 'every number checked against the data' : 'numbers could not be checked'
  return `${who} · ${check}. Correlation is not cause: price movements are shown, not explained.`
}

function Facts({ facts }: { facts: AssistantFact[] }) {
  const observed = facts.filter((f) => f.kind !== 'forecast')
  const forecast = facts.filter((f) => f.kind === 'forecast')
  if (!facts.length) return null
  return (
    <div className="mt-4 grid gap-4 md:grid-cols-2">
      {observed.length > 0 && (
        <section aria-label="Observed prices">
          <h3 className="text-sm font-semibold">Observed prices</h3>
          <ul className="mt-2 space-y-2">
            {observed.map((f, i) => (
              <li key={i} className="rounded-md border border-border p-3">
                <p className="text-sm text-muted">{f.label}{f.kind === 'statistic' ? '' : f.note ? ` · ${f.note}` : ''}</p>
                <p className="text-lg font-semibold tabular-nums">{formatPrice(f.value)} <span className="text-sm font-normal text-muted">per kg</span></p>
                <p className="flex flex-wrap items-center gap-2 text-xs text-muted">
                  <span>{f.source}</span><span aria-hidden>·</span>
                  <span>{f.kind === 'statistic' ? f.note : `Observed ${formatDate(f.date)}`}</span>
                  {f.freshness && <FreshnessPill status={f.freshness} ageDays={f.age_days} />}
                </p>
              </li>
            ))}
          </ul>
        </section>
      )}
      {forecast.length > 0 && (
        <section aria-label="Forecasts">
          <h3 className="text-sm font-semibold text-forecast-text">Forecast — an estimate, not an observed price</h3>
          <ul className="mt-2 space-y-2">
            {forecast.map((f, i) => (
              <li key={i} className="rounded-md border border-dashed border-forecast bg-forecast-soft p-3">
                <p className="text-sm text-forecast-text">{f.label} · week to {formatDate(f.date)}</p>
                <p className="text-lg font-semibold tabular-nums">{formatPrice(f.value)} <span className="text-sm font-normal text-muted">per kg (weekly average)</span></p>
                {f.note && <p className="text-xs text-muted">{f.note}</p>}
              </li>
            ))}
          </ul>
        </section>
      )}
    </div>
  )
}
