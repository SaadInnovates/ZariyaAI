import { useMemo, useState } from 'react'
import { Link } from 'react-router'
import { useCommodities, useForecast, useForecastOverview } from '../api/hooks'
import type { ForecastModel, ForecastOverviewRow } from '../api/types'
import { ForecastChart } from '../components/charts'
import { ForecastStrip } from '../components/forecast'
import { unavailableText } from '../lib/forecastText'
import { SeriesPicker } from '../components/SeriesPicker'
import { useSeriesParams } from '../components/useSeriesParams'
import { Card, ChartOrTable, Disclosure, ErrorState, ForecastStatusPill, Loading, PageHeader, PanelHeader, ScopeBar, Segmented, Table } from '../components/ui'
import { formatDate, formatDateTime, formatDecimal, formatForecast, formatPrice, plainNote, titleCase, unitWord } from '../lib/format'
import { cityOf } from '../lib/scope'
import { FORECAST_MODEL_NAME, modelFamilyLabel, modelRelease } from '../lib/brand'

export function Forecasting() {
  const sel = useSeriesParams()
  const q = useForecast({ commodity: sel.commodity, market: sel.market })
  const overview = useForecastOverview()
  const commodities = useCommodities()
  const cName = (code: string) => commodities.data?.find((c) => c.code === code)?.name_en ?? titleCase(code)
  // the series unit (bananas are per dozen): the catalog first, then the forecast response
  const unit = commodities.data?.find((c) => c.code === sel.commodity)?.default_unit ?? q.data?.unit ?? 'pkr_per_kg'

  return (
    <div>
      <PageHeader title="Forecasts" intro={`Expected weekly average wholesale price 1 to 12 weeks ahead at the Lahore, Faisalabad and Multan mandis${overview.data ? ` — ${overview.data.series.filter((s) => s.status === 'served').length} of ${overview.data.series.length} series forecast now` : ''}. A series is forecast only where recent AMIS prices exist and the model beat last week's price on it. Forecasts are estimates, always shown apart from observed prices.`} />
      <ScopeBar><div className="w-full lg:max-w-[48rem]"><SeriesPicker commodity={sel.commodity} city={sel.city} onChange={sel.set} scopeOnly /></div></ScopeBar>

      {q.isLoading && <Card><Loading lines={6} /></Card>}
      {q.isError && <ErrorState error={q.error} onRetry={() => q.refetch()} />}
      {q.data && (
        <div className="fade-in grid items-start gap-5 lg:grid-cols-[minmax(0,2fr)_minmax(0,1fr)]">
          <Card>
            <div className="mb-4 flex flex-wrap items-center gap-x-3 gap-y-2">
              <h2 className="display text-[1.5rem] font-semibold">{cName(q.data.commodity)}, {titleCase(cityOf(q.data.market))}</h2>
              <ForecastStatusPill status={q.data.status} />
            </div>
            <ForecastStrip block={q.data.forecast} status={q.data.status} reason={q.data.reason} lastObs={q.data.last_observation_date}
              series={{ commodity: q.data.commodity, market: q.data.market }} unit={unit} />
            <div className="mt-7">
              <ChartOrTable
                title={`Observed and forecast (weekly average, Rs/${unitWord(unit)})`}
                chart={<ForecastChart label="Weekly actual prices and forecast" actual={q.data.actual} forecast={q.data.forecast} />}
                table={<Table caption="Actual and forecast" head={['Week ending', 'Actual', 'Forecast']} align={['left', 'right', 'right']}
                  rows={[
                    ...(q.data.forecast?.points ?? []).slice().reverse().map((p) => [formatDate(p.target_week), '—', <span className="text-forecast-text">{formatForecast(p.yhat)}</span>]),
                    ...q.data.actual.slice().reverse().map((a) => [formatDate(a.week_end), formatPrice(a.price), '']),
                  ]} />}
                footnote={`Observed: AMIS Punjab, ${plainNote(q.data.actual_note)}. Forecast: ${q.data.forecast ? `made ${formatDateTime(q.data.forecast.generated_at)} from prices up to ${formatDate(q.data.forecast.based_on_last_observation_date)}` : 'none for this series'}.`}
              />
            </div>
          </Card>
          <ModelCard unit={unit} model={q.data.forecast?.model ?? overview.data?.production_model ?? null} loading={overview.isLoading}
            seriesName={`${cName(sel.commodity)}, ${titleCase(sel.city)}`} />
        </div>
      )}

      <Card className="mt-5" aria-labelledby="all-fc-h">
        <PanelHeader id="all-fc-h" title="All forecast series" />
        {overview.isLoading && <Loading lines={5} />}
        {overview.isError && <ErrorState error={overview.error} onRetry={() => overview.refetch()} />}
        {overview.data && (
          <>
            <p className="mb-3 text-sm text-muted">
              {overview.data.last_run
                ? <>Last forecast run {formatDateTime(overview.data.last_run.finished_at ?? overview.data.last_run.started_at)}: {overview.data.last_run.status} ({overview.data.last_run.n_served} served, {overview.data.last_run.n_unavailable} not forecast, {overview.data.last_run.n_failed} failed).</>
                : 'No forecast run yet.'}
            </p>
            <SeriesTable rows={overview.data.series} cName={cName} />
          </>
        )}
      </Card>
    </div>
  )
}

type Show = 'all' | 'served' | 'not'

/** Every series in scope (~120 rows): search by name, filter by group and by whether a forecast is shown. */
function SeriesTable({ rows, cName }: { rows: ForecastOverviewRow[]; cName: (code: string) => string }) {
  const [query, setQuery] = useState('')
  const [group, setGroup] = useState<'all' | 'perishable' | 'staple'>('all')
  const [show, setShow] = useState<Show>('all')
  const name = (s: ForecastOverviewRow) => s.name_en ?? cName(s.commodity)
  const shown = useMemo(() => {
    const q = query.trim().toLowerCase()
    return rows.filter((s) =>
      (group === 'all' || s.group === group) &&
      (show === 'all' || (show === 'served') === (s.status === 'served')) &&
      (!q || (s.name_en ?? cName(s.commodity)).toLowerCase().includes(q) || (s.name_ur ?? '').includes(q) || cityOf(s.market).includes(q)))
  }, [rows, query, group, show, cName])

  return (
    <>
      <div className="mb-3 flex flex-wrap items-end gap-x-4 gap-y-3">
        <label className="block min-w-[12rem] flex-1 text-sm font-medium sm:max-w-xs">Search
          <input type="search" className="field mt-1.5" placeholder="Commodity or city" value={query} onChange={(e) => setQuery(e.target.value)} />
        </label>
        <Segmented size="sm" label="Group" value={group} onChange={setGroup}
          options={[{ value: 'all', label: 'All' }, { value: 'perishable', label: 'Vegetables & fruit' }, { value: 'staple', label: 'Grains, pulses & more' }]} />
        <Segmented size="sm" label="Forecast" value={show} onChange={setShow}
          options={[{ value: 'all', label: 'All' }, { value: 'served', label: 'Forecast shown' }, { value: 'not', label: 'Not shown' }]} />
      </div>
      <p className="mb-2 text-xs text-muted" aria-live="polite">{shown.length} of {rows.length} series</p>
      <div className="overflow-x-auto">
        <Table stack limit={30} className="min-w-[820px]" caption="Forecast status per series" head={['Commodity', 'City', 'Status', '1 wk', '2 wk', '4 wk', '8 wk', '12 wk', 'Why / note']}
          align={['left', 'left', 'left', 'right', 'right', 'right', 'right', 'right', 'left']}
          rows={shown.map((s) => [
            <Link className="font-medium text-primary hover:underline" to={`/forecasting?commodity=${s.commodity}&city=${cityOf(s.market)}`}>{name(s)}</Link>,
            titleCase(cityOf(s.market)), <ForecastStatusPill status={s.status} />,
            ...[1, 2, 4, 8, 12].map((h) => {
              const p = s.forecast?.points.find((x) => x.horizon === h)
              return p ? <span className="text-forecast-text">{formatForecast(p.yhat)}</span> : <span className="text-muted">—</span>
            }),
            <span className="text-muted">{s.forecast ? `from prices up to ${formatDate(s.forecast.based_on_last_observation_date)}` : unavailableText(s.status, s.reason, s.last_observation_date)}</span>,
          ])} />
        {shown.length === 0 && <p className="py-6 text-center text-sm text-muted">No series match. Clear the search or pick "All".</p>}
      </div>
    </>
  )
}

function ModelCard({ model, loading, seriesName, unit }: { model: (ForecastModel & { stage?: string }) | null; loading: boolean; seriesName: string; unit: string }) {
  return (
    <Card aria-labelledby="model-h">
      <h2 id="model-h" className="section-title">The forecasting model</h2>
      {loading && !model?.name && <Loading lines={3} />}
      {!loading && !model && (
        <p className="mt-2 text-sm text-muted">No model is in production yet. A model is served only after it beats the simple "same as last week" forecast on past data (the promotion gate).</p>
      )}
      {model?.name && (
        <dl className="mt-3 text-sm">
          <div className="flex justify-between gap-3 border-b border-border py-2"><dt className="text-muted">Name</dt><dd className="text-right">{FORECAST_MODEL_NAME}</dd></div>
          {model.version && <div className="flex justify-between gap-3 border-b border-border py-2"><dt className="text-muted">Version</dt><dd className="num text-right">{modelRelease(model.version)}</dd></div>}
          <div className="flex justify-between gap-3 border-b border-border py-2"><dt className="text-muted">Type</dt><dd className="text-right">{modelFamilyLabel(model.family)}</dd></div>
          {model.family === 'ensemble' ? (
            <div className="flex justify-between gap-3 py-2"><dt className="shrink-0 text-muted">Training</dt><dd className="text-right">A pretrained model blended with a copy of it fine-tuned on AMIS prices{model.trained_until ? ` up to ${formatDate(model.trained_until)}` : ''}</dd></div>
          ) : model.family === 'foundation' ? (
            <div className="flex justify-between gap-3 py-2"><dt className="shrink-0 text-muted">Training</dt><dd className="text-right">Pretrained, not trained on our prices; reads each series' weekly prices up to the forecast week</dd></div>
          ) : model.trained_until && <div className="flex justify-between gap-3 py-2"><dt className="text-muted">Trained on data up to</dt><dd>{formatDate(model.trained_until)}</dd></div>}
        </dl>
      )}
      {model?.series_metrics ? (
        <SeriesCheck name={seriesName} model={model} />
      ) : model?.metrics_by_horizon && (
        <>
          <h3 className="mt-6 text-sm font-semibold">How reliable is this forecast?</h3>
          <ul className="mt-2 space-y-2 text-sm">
            {horizons(model.metrics_by_horizon).map(([h, m]) => (
              <li key={h}>
                <span className="font-medium">{h} week{h === '1' ? '' : 's'} ahead:</span>{' '}
                {m.mae != null ? <>off by <span className="num font-medium">{formatPrice(m.mae)}</span> per {unitWord(unit)} on average</> : 'no error figure'}
                {m.mase != null && <span className="text-muted"> — {versusNaive(m.mase)}</span>}
              </li>
            ))}
          </ul>
          <p className="mt-2 text-xs text-muted">Measured on past weeks the model had not seen, over all forecast series together. "Last week's price" is the simple guess every forecast must beat before it is published.</p>
          <h3 className="mt-5 mb-1 text-sm font-semibold">Exact figures</h3>
          <Table caption="Model accuracy by horizon" head={['Weeks ahead', 'MASE', `MAE (Rs/${unitWord(unit)})`]} align={['left', 'right', 'right']}
            rows={horizons(model.metrics_by_horizon).map(([h, m]) => [h, formatDecimal(m.mase), formatDecimal(m.mae)])} />
          <p className="mt-2 text-xs text-muted">MASE below 1 means the model's average error is smaller than simply repeating last week's price. MAE is the average error in rupees per {unitWord(unit)}.</p>
        </>
      )}
    </Card>
  )
}

const horizons = (m: NonNullable<ForecastModel['metrics_by_horizon']>) => Object.entries(m).sort(([a], [b]) => Number(a) - Number(b))

/** This series' own walk-forward check, one plain line per horizon, with a small meter against "same as last week". */
function SeriesCheck({ name, model }: { name: string; model: ForecastModel }) {
  const sm = model.series_metrics ?? {}
  const pooled = model.metrics_by_horizon ?? {}
  const min = model.series_min_checks ?? 20
  const hs = ['1', '2', '4', '8', '12']
  return (
    <>
      <h3 className="mt-6 text-sm font-semibold">How reliable is this forecast?</h3>
      <p className="mt-1 text-sm text-muted">Tested on {name}: the model forecast past weeks it had not seen, and each forecast was compared with simply repeating last week's price.</p>
      <ul className="mt-3 space-y-3">
        {hs.map((h) => {
          const m = sm[h]
          const served = m != null && m.mase < 1 && m.n >= min
          const gain = m ? Math.round((1 - m.mase) * 100) : null
          return (
            <li key={h} className="text-sm">
              <div className="flex items-baseline justify-between gap-3">
                <span className="font-medium">{h} week{h === '1' ? '' : 's'} ahead</span>
                <span className={`text-xs font-medium ${served ? 'text-fresh' : 'text-muted'}`}>{served ? 'Shown' : 'Not shown'}</span>
              </div>
              {m ? (
                <>
                  <p className="mt-0.5 text-muted">
                    {served
                      ? <>Error <span className="num font-medium text-text">{gain} % smaller</span> than last week's price</>
                      : m.n < min ? <>Too few past forecasts to judge ({m.n}; needs {min})</>
                        : <>Not better than last week's price here (error {Math.abs(gain ?? 0)} % larger)</>}
                    <span> · {m.n} past weeks checked</span>
                  </p>
                  <ErrorMeter mase={m.mase} />
                </>
              ) : <p className="mt-0.5 text-muted">Not evaluated for this series.</p>}
            </li>
          )
        })}
      </ul>
      <p className="mt-3 text-xs text-muted">Bar: the model's average error; the grey tick is "same as last week". Shorter is better; a horizon is shown only when its bar ends left of the tick.</p>
      <Disclosure summary="Exact figures" className="mt-4 text-sm">
        <Table caption="Accuracy of this series and of all series" head={['Weeks', 'MASE here', 'Checks', 'All series']} align={['left', 'right', 'right', 'right']}
          rows={hs.map((h) => [h, formatDecimal(sm[h]?.mase), sm[h]?.n ?? '—', formatDecimal(pooled[h]?.mase)])} />
        <p className="mt-2 text-xs text-muted">MASE = the model's average error divided by the error of repeating last week's price (below 1 is better). "All series" pools the {model.series_evaluated ?? ''} series the model was tested on. A horizon is shown only with MASE below 1 over at least {min} past forecasts.
          {pooled['1']?.mae != null && <> Across all series the average error is {hs.map((h) => pooled[h]?.mae != null ? `${formatPrice(pooled[h]!.mae)} (${h} wk)` : null).filter(Boolean).join(', ')} per unit of sale (per kg for almost every series).</>}</p>
      </Disclosure>
    </>
  )
}

function ErrorMeter({ mase }: { mase: number }) {
  const scale = 1.5                                   // the meter spans 0 .. 150 % of the naive error
  const w = Math.min(mase / scale, 1) * 100
  const line = (1 / scale) * 100
  return (
    <div className="relative mt-1.5 h-2 rounded-full bg-sunken" aria-hidden>
      <div className={`h-2 rounded-full ${mase < 1 ? 'bg-series-3' : 'bg-heat-down-4'}`} style={{ width: `${w}%` }} />
      {/* the benchmark: "same as last week" */}
      <div className="absolute -top-1 h-4 w-0.5 rounded-full bg-faint" style={{ left: `${line}%` }} />
    </div>
  )
}

/** MASE in words: the model's error relative to repeating last week's price. */
function versusNaive(mase: number): string {
  if (mase < 0.9) return "clearly closer than repeating last week's price"
  if (mase < 1) return "a little closer than repeating last week's price"
  return "no closer than repeating last week's price"
}
