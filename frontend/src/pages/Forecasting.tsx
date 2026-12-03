import { Link } from 'react-router'
import { useCommodities, useForecast, useForecastOverview } from '../api/hooks'
import type { ForecastModel } from '../api/types'
import { ForecastChart } from '../components/charts'
import { ForecastStrip } from '../components/forecast'
import { unavailableText } from '../lib/forecastText'
import { SeriesPicker } from '../components/SeriesPicker'
import { useSeriesParams } from '../components/useSeriesParams'
import { Card, ChartOrTable, ErrorState, ForecastStatusPill, Loading, PageHeader, Table } from '../components/ui'
import { formatDate, formatDateTime, formatPrice, titleCase } from '../lib/format'
import { cityOf } from '../lib/scope'

export function Forecasting() {
  const sel = useSeriesParams()
  const q = useForecast({ commodity: sel.commodity, market: sel.market })
  const overview = useForecastOverview()
  const commodities = useCommodities()
  const cName = (code: string) => commodities.data?.find((c) => c.code === code)?.name_en ?? titleCase(code)

  return (
    <div>
      <PageHeader title="Forecasting" intro="Expected weekly average wholesale price 1, 2 and 4 weeks ahead, for the 21 series with enough recent AMIS data. Forecasts are estimates — always shown apart from observed prices." />
      <Card className="mb-4"><SeriesPicker commodity={sel.commodity} city={sel.city} onChange={sel.set} scopeOnly /></Card>

      {q.isLoading && <Card><Loading lines={6} /></Card>}
      {q.isError && <ErrorState error={q.error} onRetry={() => q.refetch()} />}
      {q.data && (
        <div className="fade-in grid gap-4 lg:grid-cols-[minmax(0,2fr)_minmax(0,1fr)]">
          <Card>
            <div className="mb-3 flex flex-wrap items-center gap-2">
              <h2 className="text-lg font-semibold">{cName(q.data.commodity)} · {titleCase(cityOf(q.data.market))}</h2>
              <ForecastStatusPill status={q.data.status} />
            </div>
            <ForecastStrip block={q.data.forecast} status={q.data.status} reason={q.data.reason} lastObs={q.data.last_observation_date} />
            <div className="mt-5">
              <ChartOrTable
                title="Actual vs forecast (weekly average, Rs/kg)"
                chart={<ForecastChart label="Weekly actual prices and forecast" actual={q.data.actual} forecast={q.data.forecast} />}
                table={<Table caption="Actual and forecast" head={['Week ending', 'Actual', 'Forecast']}
                  rows={[
                    ...(q.data.forecast?.points ?? []).slice().reverse().map((p) => [formatDate(p.target_week), '—', <span className="text-forecast-text">{formatPrice(p.yhat)}</span>]),
                    ...q.data.actual.slice().reverse().map((a) => [formatDate(a.week_end), formatPrice(a.price), '']),
                  ]} />}
                footnote={`${q.data.actual_note}. Solid line = observed; dashed = forecast.`}
              />
            </div>
          </Card>
          <ModelCard model={q.data.forecast?.model ?? overview.data?.production_model ?? null} loading={overview.isLoading} />
        </div>
      )}

      <Card className="mt-4">
        <h2 className="mb-2 text-base font-semibold">All forecast series</h2>
        {overview.isLoading && <Loading lines={5} />}
        {overview.isError && <ErrorState error={overview.error} onRetry={() => overview.refetch()} />}
        {overview.data && (
          <>
            <p className="mb-2 text-sm text-muted">
              {overview.data.last_run
                ? <>Last forecast run {formatDateTime(overview.data.last_run.finished_at ?? overview.data.last_run.started_at)}: {overview.data.last_run.status} ({overview.data.last_run.n_served} served, {overview.data.last_run.n_unavailable} not forecast, {overview.data.last_run.n_failed} failed).</>
                : 'No forecast run yet.'}
            </p>
            <div className="max-h-96 overflow-auto">
              <Table caption="Forecast status per series" head={['Commodity', 'City', 'Status', 'Next week', 'Why / note']}
                rows={overview.data.series.map((s) => [
                  <Link className="text-primary hover:underline" to={`/forecasting?commodity=${s.commodity}&city=${cityOf(s.market)}`}>{cName(s.commodity)}</Link>,
                  titleCase(cityOf(s.market)), <ForecastStatusPill status={s.status} />,
                  s.forecast ? formatPrice(s.forecast.points[0]?.yhat) : '—',
                  s.forecast ? `from prices up to ${formatDate(s.forecast.based_on_last_observation_date)}` : unavailableText(s.status, s.reason, s.last_observation_date),
                ])} />
            </div>
          </>
        )}
      </Card>
    </div>
  )
}

function ModelCard({ model, loading }: { model: (ForecastModel & { stage?: string }) | null; loading: boolean }) {
  return (
    <Card aria-labelledby="model-h">
      <h2 id="model-h" className="text-base font-semibold">Model</h2>
      {loading && <Loading lines={3} />}
      {!loading && !model && (
        <p className="mt-2 text-sm text-muted">No model is in production yet. A model is served only after it beats the simple "same as last week" forecast on past data (the promotion gate).</p>
      )}
      {model && (
        <dl className="mt-2 space-y-1 text-sm">
          <div className="flex justify-between gap-2"><dt className="text-muted">Name</dt><dd>{model.name} {model.version}</dd></div>
          {model.family && <div className="flex justify-between gap-2"><dt className="text-muted">Type</dt><dd>{model.family}</dd></div>}
          {model.trained_until && <div className="flex justify-between gap-2"><dt className="text-muted">Trained on data up to</dt><dd>{formatDate(model.trained_until)}</dd></div>}
        </dl>
      )}
      {model?.metrics_by_horizon && (
        <>
          <h3 className="mt-4 text-sm font-semibold">Accuracy on past data</h3>
          <Table caption="Model accuracy by horizon" head={['Weeks ahead', 'MASE', 'MAE (Rs/kg)']}
            rows={Object.entries(model.metrics_by_horizon).sort(([a], [b]) => Number(a) - Number(b))
              .map(([h, m]) => [h, m.mase?.toFixed(2) ?? '—', m.mae?.toFixed(2) ?? '—'])} />
          <p className="mt-2 text-xs text-muted">MASE below 1 means the model's average error is smaller than simply repeating last week's price. MAE is the average error in rupees per kg.</p>
        </>
      )}
    </Card>
  )
}
