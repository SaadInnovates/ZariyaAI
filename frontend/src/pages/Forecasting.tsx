import { useMemo, useState } from 'react'
import { Link } from 'react-router'
import { useCommodities, useForecast, useForecastOverview } from '../api/hooks'
import type { ForecastModel, ForecastOverviewRow } from '../api/types'
import { ForecastChart } from '../components/charts'
import { ForecastStrip } from '../components/forecast'
import { unavailableText } from '../lib/forecastText'
import { SeriesPicker } from '../components/SeriesPicker'
import { useSeriesParams } from '../components/useSeriesParams'
import { Card, ChartOrTable, ErrorState, ForecastStatusPill, Loading, PageHeader, PanelHeader, Segmented, Table } from '../components/ui'
import { formatDate, formatDateTime, formatPrice, titleCase } from '../lib/format'
import { cityOf } from '../lib/scope'
import { FORECAST_MODEL_NAME, modelFamilyLabel, modelRelease } from '../lib/brand'

export function Forecasting() {
  const sel = useSeriesParams()
  const q = useForecast({ commodity: sel.commodity, market: sel.market })
  const overview = useForecastOverview()
  const commodities = useCommodities()
  const cName = (code: string) => commodities.data?.find((c) => c.code === code)?.name_en ?? titleCase(code)

  return (
    <div>
      <PageHeader title="Forecasts" intro={`Expected weekly average wholesale price 1, 2 and 4 weeks ahead at the Lahore, Faisalabad and Multan mandis${overview.data ? ` — ${overview.data.series.filter((s) => s.status === 'served').length} of ${overview.data.series.length} series forecast now` : ''}. A series is forecast only where recent AMIS prices exist and the model beat last week's price on it. Forecasts are estimates, always shown apart from observed prices.`} />
      <Card className="mb-5"><SeriesPicker commodity={sel.commodity} city={sel.city} onChange={sel.set} scopeOnly /></Card>

      {q.isLoading && <Card><Loading lines={6} /></Card>}
      {q.isError && <ErrorState error={q.error} onRetry={() => q.refetch()} />}
      {q.data && (
        <div className="fade-in grid items-start gap-5 lg:grid-cols-[minmax(0,2fr)_minmax(0,1fr)]">
          <Card>
            <div className="mb-4 flex flex-wrap items-center gap-x-3 gap-y-2">
              <h2 className="display text-[1.5rem] font-semibold">{cName(q.data.commodity)}, {titleCase(cityOf(q.data.market))}</h2>
              <ForecastStatusPill status={q.data.status} />
            </div>
            <ForecastStrip block={q.data.forecast} status={q.data.status} reason={q.data.reason} lastObs={q.data.last_observation_date} />
            <div className="mt-7">
              <ChartOrTable
                title="Actual vs forecast (weekly average, Rs/kg)"
                chart={<ForecastChart label="Weekly actual prices and forecast" actual={q.data.actual} forecast={q.data.forecast} />}
                table={<Table caption="Actual and forecast" head={['Week ending', 'Actual', 'Forecast']} align={['left', 'right', 'right']}
                  rows={[
                    ...(q.data.forecast?.points ?? []).slice().reverse().map((p) => [formatDate(p.target_week), '—', <span className="text-forecast-text">{formatPrice(p.yhat)}</span>]),
                    ...q.data.actual.slice().reverse().map((a) => [formatDate(a.week_end), formatPrice(a.price), '']),
                  ]} />}
                footnote={`Actuals: AMIS Punjab, ${q.data.actual_note}. Solid blue line = observed; dashed amber = forecast.`}
              />
            </div>
          </Card>
          <ModelCard model={q.data.forecast?.model ?? overview.data?.production_model ?? null} loading={overview.isLoading} />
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
      <div className="max-h-[32rem] overflow-auto">
        <Table className="min-w-[680px]" caption="Forecast status per series" head={['Commodity', 'City', 'Status', '1 wk', '2 wk', '4 wk', 'Why / note']}
          align={['left', 'left', 'left', 'right', 'right', 'right', 'left']}
          rows={shown.map((s) => [
            <Link className="font-medium text-primary hover:underline" to={`/forecasting?commodity=${s.commodity}&city=${cityOf(s.market)}`}>{name(s)}</Link>,
            titleCase(cityOf(s.market)), <ForecastStatusPill status={s.status} />,
            ...[1, 2, 4].map((h) => {
              const p = s.forecast?.points.find((x) => x.horizon === h)
              return p ? <span className="text-forecast-text">{formatPrice(p.yhat)}</span> : <span className="text-muted">—</span>
            }),
            <span className="text-muted">{s.forecast ? `from prices up to ${formatDate(s.forecast.based_on_last_observation_date)}` : unavailableText(s.status, s.reason, s.last_observation_date)}</span>,
          ])} />
        {shown.length === 0 && <p className="py-6 text-center text-sm text-muted">No series match. Clear the search or pick "All".</p>}
      </div>
    </>
  )
}

function ModelCard({ model, loading }: { model: (ForecastModel & { stage?: string }) | null; loading: boolean }) {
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
          {model.family === 'foundation' ? (
            <div className="flex justify-between gap-3 py-2"><dt className="shrink-0 text-muted">Training</dt><dd className="text-right">Pretrained, not trained on our prices; reads each series' weekly prices up to the forecast week</dd></div>
          ) : model.trained_until && <div className="flex justify-between gap-3 py-2"><dt className="text-muted">Trained on data up to</dt><dd>{formatDate(model.trained_until)}</dd></div>}
        </dl>
      )}
      {model?.metrics_by_horizon && (
        <>
          <h3 className="mt-6 text-sm font-semibold">How reliable is this forecast?</h3>
          <ul className="mt-2 space-y-2 text-sm">
            {horizons(model.metrics_by_horizon).map(([h, m]) => (
              <li key={h}>
                <span className="font-medium">{h} week{h === '1' ? '' : 's'} ahead:</span>{' '}
                {m.mae != null ? <>off by <span className="num font-medium">{formatPrice(m.mae)}</span> per kg on average</> : 'no error figure'}
                {m.mase != null && <span className="text-muted"> — {versusNaive(m.mase)}</span>}
              </li>
            ))}
          </ul>
          <p className="mt-2 text-xs text-muted">Measured on past weeks the model had not seen. "Last week's price" is the simple guess every forecast must beat before it is published.</p>
          <h3 className="mt-5 mb-1 text-sm font-semibold">Exact figures</h3>
          <Table caption="Model accuracy by horizon" head={['Weeks ahead', 'MASE', 'MAE (Rs/kg)']} align={['left', 'right', 'right']}
            rows={horizons(model.metrics_by_horizon).map(([h, m]) => [h, m.mase?.toFixed(2) ?? '—', m.mae?.toFixed(2) ?? '—'])} />
          <p className="mt-2 text-xs text-muted">MASE below 1 means the model's average error is smaller than simply repeating last week's price. MAE is the average error in rupees per kg.</p>
        </>
      )}
    </Card>
  )
}

const horizons = (m: NonNullable<ForecastModel['metrics_by_horizon']>) => Object.entries(m).sort(([a], [b]) => Number(a) - Number(b))

/** MASE in words: the model's error relative to repeating last week's price. */
function versusNaive(mase: number): string {
  if (mase < 0.9) return "clearly closer than repeating last week's price"
  if (mase < 1) return "a little closer than repeating last week's price"
  return "no closer than repeating last week's price"
}
