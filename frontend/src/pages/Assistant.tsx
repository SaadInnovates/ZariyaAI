import { useEffect, useRef, useState, type FormEvent } from 'react'
import { useAskAssistant, useAssistantStatus } from '../api/hooks'
import type { AssistantAnswer, AssistantFact } from '../api/types'
import { IconInfo, IconSend } from '../components/icons'
import { ForecastCell } from '../components/forecast'
import { Disclosure, ErrorState, PageHeader, PriceFigure, Segmented, SourceLine } from '../components/ui'
import { ASSISTANT_NAME, scrubModelNames } from '../lib/brand'
import { titleCase, unitWord } from '../lib/format'

type Lang = 'auto' | 'en' | 'ur'
interface Turn { id: number; question: string; answer?: AssistantAnswer; error?: unknown }

// Example wording only (the analyst resolves names against the catalog; nothing here is data).
const EXAMPLES = [
  'What is the tomato price in Lahore?',
  'Compare onion prices in Lahore, Faisalabad and Multan',
  'Forecast for potato in Multan',
  'Which commodities grew fastest in Lahore?',
  'Is it worth storing potato in Lahore?',
  'لاہور میں پیاز کی قیمت کیا ہے؟',
  'How fresh is the AMIS data?',
]

/** The Zariya Assistant: every number comes from Zariya's own services (checked server-side), with date and source;
 *  forecasts are shown apart from observed prices. Without an AI connection the server answers from templates and
 *  says so. The interface never names the model or provider behind it (presentation only; see lib/brand.ts). */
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
    <div className="max-w-[48rem]">
      <PageHeader title={ASSISTANT_NAME} intro="Ask about mandi prices, trends, forecasts and how fresh the data is, in English or Urdu. Answers use only Zariya’s own data." />

      {status.data && (
        <p className="-mt-3 mb-6 flex items-start gap-2 text-sm text-muted sm:-mt-5" data-testid="assistant-mode">
          <IconInfo aria-hidden size={16} className="mt-0.5 shrink-0 text-faint" />
          <span>
            {status.data.llm_configured
              ? <>Answers are written by the {ASSISTANT_NAME}; every number in them is checked against Zariya’s data before it is shown.</>
              : <>Automatic mode: no AI model is connected, so answers are short summaries built directly from Zariya’s data.</>}
          </span>
        </p>
      )}

      <div className="space-y-8" aria-live="polite">
        {turns.length === 0 && (
          <section aria-labelledby="try-h" className="border-y border-border py-6">
            <h2 id="try-h" className="section-title">Try a question</h2>
            <ul className="mt-3 flex flex-wrap gap-2">
              {EXAMPLES.map((e) => (
                <li key={e}>
                  <button type="button" onClick={() => submit(e)} dir="auto"
                    className="rounded-full border border-border-strong bg-surface px-3.5 py-1.5 text-sm transition-colors duration-150 hover:border-primary-line hover:bg-primary-soft hover:text-primary">
                    {e}
                  </button>
                </li>
              ))}
            </ul>
          </section>
        )}
        {turns.map((t) => <TurnView key={t.id} turn={t} onRetry={() => submit(t.question)} />)}
        <div ref={bottom} />
      </div>

      {/* docked to the bottom on phones, above the home indicator (safe area) */}
      <form onSubmit={onSubmit} className="sticky bottom-0 z-[var(--z-sticky)] -mx-4 mt-8 border-t border-border bg-bg/95 px-4 pt-3 pb-[max(1rem,env(safe-area-inset-bottom))] sm:mx-0 sm:border-0 sm:bg-bg sm:px-0 sm:pt-4">
        <div className="rounded-card border border-border-strong bg-surface p-2 shadow-[var(--shadow-float)] focus-within:border-primary">
          <label htmlFor="assistant-q" className="sr-only">Your question</label>
          <div className="flex items-center gap-2">
            <input id="assistant-q" type="text" dir="auto" value={query} maxLength={500} autoComplete="off"
              onChange={(e) => setQuery(e.target.value)} placeholder="Ask, for example: tomato price in Lahore"
              className="min-w-0 flex-1 bg-transparent px-2.5 py-2 text-base outline-none placeholder:text-faint" />
            <button type="submit" disabled={ask.isPending || query.trim().length < 2} className="btn btn-primary btn-sm min-h-11 sm:min-h-9">
              <IconSend size={15} />{ask.isPending ? 'Answering…' : 'Ask'}
            </button>
          </div>
          <div className="mt-1.5 flex flex-wrap items-center justify-between gap-2 border-t border-border px-1.5 pt-2">
            <Segmented size="sm" label="Answer language" value={lang} onChange={setLang}
              options={[{ value: 'auto', label: 'Same as question' }, { value: 'en', label: 'English' }, { value: 'ur', label: 'اردو' }]} />
            <span className="hidden text-xs text-muted sm:inline">Numbers come only from Zariya’s data</span>
          </div>
        </div>
      </form>
    </div>
  )
}

function TurnView({ turn, onRetry }: { turn: Turn; onRetry: () => void }) {
  const a = turn.answer
  return (
    <article className="scroll-mt-16 space-y-3 lg:scroll-mt-4" aria-label={`Question: ${turn.question}`}>
      <p dir="auto" className="ml-auto w-fit max-w-[85%] rounded-card rounded-br-sm bg-sunken px-4 py-2.5 text-text">{turn.question}</p>
      {!a && !turn.error && (
        <p role="status" className="flex items-center gap-2 text-sm text-muted">
          <span aria-hidden className="size-1.5 animate-pulse rounded-full bg-primary" />Looking this up in Zariya’s data…
        </p>
      )}
      {turn.error !== undefined && <ErrorState error={turn.error} onRetry={onRetry} />}
      {a && (
        <div className="rounded-card border border-border bg-surface p-4 sm:p-5">
          <p className="mb-2 text-xs font-medium text-muted">{ASSISTANT_NAME}</p>
          <p lang={a.language} dir={a.language === 'ur' ? 'rtl' : 'ltr'} className={`whitespace-pre-line ${a.language === 'ur' ? 'urdu text-lg' : 'text-[1.0125rem] leading-relaxed'}`}>{scrubModelNames(a.text)}</p>
          <Facts facts={a.facts} />
          <p className="mt-4 border-t border-border pt-3 text-xs text-muted">{footer(a)}</p>
          {a.tools_used.length > 0 && (
            <Disclosure summary="Data used" className="mt-2 text-xs text-muted">
              <ul className="space-y-0.5 pl-4">
                {a.tools_used.map((c, i) => (
                  <li key={i} className="list-disc">
                    <span className="font-medium text-text">{titleCase(c.name.replace(/^get_/, ''))}</span>{' '}
                    {Object.entries(c.args).filter(([, v]) => v !== null && v !== undefined).map(([k, v]) => `${k.replace(/_/g, ' ')}: ${Array.isArray(v) ? v.join(', ') : String(v)}`).join('; ')}
                  </li>
                ))}
              </ul>
            </Disclosure>
          )}
        </div>
      )}
    </article>
  )
}

function footer(a: AssistantAnswer): string {
  if (a.mode === 'clarify') return 'The assistant needs a little more detail to answer.'
  if (a.mode === 'error') return 'Something went wrong; no data was shown.'
  const who = a.mode === 'llm' ? `Written by the ${ASSISTANT_NAME}` : 'Automatic summary from Zariya data'
  const check = a.numbers_verified ? 'every number checked against the data' : 'numbers could not be checked'
  return `${who}; ${check}. Correlation is not cause: price movements are shown, not explained.`
}

function Facts({ facts }: { facts: AssistantFact[] }) {
  const observed = facts.filter((f) => f.kind !== 'forecast')
  const forecast = facts.filter((f) => f.kind === 'forecast')
  if (!facts.length) return null
  return (
    <div className="mt-5 grid gap-4 md:grid-cols-2">
      {observed.length > 0 && (
        <section aria-label="Observed prices">
          <h3 className="text-sm font-semibold">Observed prices</h3>
          <ul className="mt-2 space-y-2">
            {observed.map((f, i) => (
              <li key={i} className="rounded-md border border-border bg-bg/60 p-3">
                <p className="text-sm text-muted">{f.label}{f.kind === 'statistic' ? '' : f.note ? `, ${scrubModelNames(f.note)}` : ''}</p>
                <p className="mt-0.5 text-xl font-semibold"><PriceFigure value={f.value} old={!!f.freshness && f.freshness !== 'fresh'} /> <span className="font-sans text-sm font-normal tracking-normal text-muted">per {unitWord(f.unit)}</span></p>
                <div className="mt-1.5">
                  {f.kind !== 'statistic' && f.source && f.date
                    ? <SourceLine source={f.source} date={f.date} status={f.freshness ?? undefined} ageDays={f.age_days} />
                    : <p className="text-xs text-muted"><span className="font-medium text-text">{f.source}</span> {scrubModelNames(f.note)}</p>}
                </div>
              </li>
            ))}
          </ul>
        </section>
      )}
      {forecast.length > 0 && (
        <section aria-label="Forecasts">
          <h3 className="text-sm font-semibold text-forecast-text">Forecast — an estimate, not an observed price</h3>
          <ul className="mt-2 grid grid-cols-2 divide-x divide-dashed divide-forecast/45 rounded-md border border-dashed border-forecast/45 bg-forecast-soft/60" aria-label="Forecast figures">
            {forecast.map((f, i) => (
              <ForecastCell key={i} horizon={0} title={f.label} point={{ yhat: f.value ?? NaN, lower: null, upper: null, target_week: f.date ?? '' }} />
            ))}
          </ul>
          {forecast.some((f) => f.note) && <p className="mt-1.5 text-xs text-muted">{[...new Set(forecast.map((f) => f.note && scrubModelNames(f.note)).filter(Boolean))].join(' ')}</p>}
        </section>
      )}
    </div>
  )
}
