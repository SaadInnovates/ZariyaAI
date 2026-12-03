import { useState } from 'react'
import { useDataHealth, useHealth, useIngestionRuns, useWeather } from '../api/hooks'
import { WeatherChart } from '../components/charts'
import { Card, ChartOrTable, EmptyState, ErrorState, FreshnessPill, Loading, PageHeader, Segmented, Table } from '../components/ui'
import { formatDate, formatDateTime, titleCase } from '../lib/format'
import { SCOPE_CITIES } from '../lib/scope'

const RUN_CLS: Record<string, string> = { success: 'text-fresh', partial: 'text-delayed', failed: 'text-stale', running: 'text-primary' }

export function DataHealth() {
  const health = useHealth()
  const data = useDataHealth()
  const runs = useIngestionRuns(15)
  const [city, setCity] = useState('lahore')
  const weather = useWeather(city)
  const [onlyScope, setOnlyScope] = useState(true)

  return (
    <div className="space-y-4">
      <PageHeader title="Data health" intro="How fresh each source is, what the collection jobs did recently, and whether the forecasting service is up." />

      <Card aria-labelledby="svc-h">
        <h2 id="svc-h" className="mb-2 text-base font-semibold">Services</h2>
        {health.isLoading && <Loading lines={2} />}
        {health.isError && <ErrorState error={health.error} onRetry={() => health.refetch()} />}
        {health.data && (
          <ul className="grid gap-2 sm:grid-cols-3">
            <ServiceRow name="Database" ok={health.data.database === 'ok'} detail={health.data.database === 'ok' ? 'Reachable' : 'Not reachable'} />
            <ServiceRow name="Forecast service" ok={health.data.ml_service.status === 'ok'}
              detail={health.data.ml_service.status === 'unavailable' ? 'ML service unavailable — pages show the last stored forecasts'
                : health.data.ml_service.model_loaded ? `Model ${health.data.ml_service.model?.name} ${health.data.ml_service.model?.version}` : 'Running, no model promoted yet'} />
            <ServiceRow name="Last forecast run" ok={health.data.forecast_last_run?.status === 'success'}
              detail={health.data.forecast_last_run ? `${health.data.forecast_last_run.status}, ${formatDateTime(health.data.forecast_last_run.finished_at ?? health.data.forecast_last_run.started_at)}` : 'None yet'} />
          </ul>
        )}
      </Card>

      <Card aria-labelledby="src-h">
        <h2 id="src-h" className="mb-2 text-base font-semibold">Sources</h2>
        {data.isLoading && <Loading lines={3} />}
        {data.isError && <ErrorState error={data.error} onRetry={() => data.refetch()} />}
        {data.data && (
          <Table caption="Source freshness" head={['Source', 'Latest data', 'Status']}
            rows={data.data.sources.map((s) => [s.source.toUpperCase(), formatDate(s.latest_observation_date), <FreshnessPill status={s.status} ageDays={s.age_days} />])} />
        )}
      </Card>

      <Card aria-labelledby="series-h">
        <div className="mb-2 flex flex-wrap items-center justify-between gap-2">
          <h2 id="series-h" className="text-base font-semibold">Price series</h2>
          <label className="flex items-center gap-2 text-sm"><input type="checkbox" checked={onlyScope} onChange={(e) => setOnlyScope(e.target.checked)} />Only Lahore, Faisalabad, Multan AMIS</label>
        </div>
        {data.data && (
          <div className="max-h-96 overflow-auto">
            <Table caption="Series freshness" head={['Commodity', 'Market', 'Type', 'Latest', 'Status']}
              rows={data.data.series.filter((s) => !onlyScope || SCOPE_CITIES.some((c) => s.market === `${c}_amis`))
                .map((s) => [titleCase(s.commodity), titleCase(s.market), s.price_type, formatDate(s.latest_observation_date), <FreshnessPill status={s.status} ageDays={s.age_days} />])} />
          </div>
        )}
      </Card>

      <Card aria-labelledby="runs-h">
        <h2 id="runs-h" className="mb-2 text-base font-semibold">Recent collection runs</h2>
        {runs.isLoading && <Loading lines={4} />}
        {runs.isError && <ErrorState error={runs.error} onRetry={() => runs.refetch()} />}
        {runs.data && (runs.data.runs.length === 0 ? <EmptyState title="No runs recorded yet" /> : (
          <div className="max-h-96 overflow-auto">
            <Table caption="Ingestion runs" head={['Started', 'Job', 'Status', 'New', 'Updated', 'Rejected', 'Note']}
              rows={runs.data.runs.map((r) => [formatDateTime(r.started_at), r.job_name, <span className={`font-medium ${RUN_CLS[r.status] ?? ''}`}>{r.status}</span>,
                r.rows_inserted, r.rows_updated, r.rows_rejected, <span className="text-xs text-muted">{r.error_summary.split('\n')[0]}</span>])} />
          </div>
        ))}
      </Card>

      <Card aria-labelledby="wx-h">
        <div className="mb-2 flex flex-wrap items-center justify-between gap-2">
          <h2 id="wx-h" className="text-base font-semibold">Weather (model input)</h2>
          <Segmented label="City" value={city} onChange={setCity} options={SCOPE_CITIES.map((c) => ({ value: c, label: titleCase(c) }))} />
        </div>
        {weather.isLoading && <Loading lines={4} />}
        {weather.isError && <ErrorState error={weather.error} onRetry={() => weather.refetch()} />}
        {weather.data && (weather.data.weekly.length === 0 ? <EmptyState title="No weather data yet">{weather.data.note}</EmptyState> : (
          <ChartOrTable
            title={`Last 12 weeks, up to ${formatDate(weather.data.latest_date)}`}
            chart={<WeatherChart label="Weekly temperature and rainfall" weekly={weather.data.weekly} />}
            table={<Table caption="Weekly weather" head={['Week ending', 'Mean °C', 'Normal °C', 'Difference', 'Rain mm', 'Normal mm']}
              rows={[...weather.data.weekly].reverse().map((w) => [formatDate(w.week_end), w.temp_mean_c, w.temp_normal_c, w.temp_anomaly_c, w.precip_mm, w.precip_normal_mm])} />}
            footnote={<>{weather.data.credit}. Normal = the same week averaged over {weather.data.normal_period}.</>}
          />
        ))}
      </Card>
    </div>
  )
}

function ServiceRow({ name, ok, detail }: { name: string; ok: boolean; detail: string }) {
  return (
    <li className={`rounded-card border p-3 ${ok ? 'border-fresh/30 bg-fresh-soft' : 'border-delayed/30 bg-delayed-soft'}`}>
      <p className="text-sm font-medium">{ok ? '● ' : '○ '}{name}: <span className={ok ? 'text-fresh' : 'text-delayed'}>{ok ? 'OK' : 'Attention'}</span></p>
      <p className="mt-0.5 text-xs text-text">{detail}</p>
    </li>
  )
}
