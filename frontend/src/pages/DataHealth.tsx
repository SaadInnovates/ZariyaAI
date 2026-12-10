import { useState } from 'react'
import { useCatalogOverview, useCommodities, useDataHealth, useHealth, useIngestionRuns, useWeather } from '../api/hooks'
import type { FreshnessStatus } from '../api/types'
import { WeatherChart } from '../components/charts'
import { Card, ChartOrTable, EmptyState, ErrorState, FreshnessPill, Loading, PageHeader, RunStatusPill, Segmented, StatusPill, Table } from '../components/ui'
import { formatDate, formatDateTime, titleCase } from '../lib/format'
import { SCOPE_CITIES } from '../lib/scope'

// Worst first: the series that need attention are at the top of the list.
const SEVERITY: Record<FreshnessStatus, number> = { source_unavailable: 0, stale: 1, delayed: 2, no_data: 3, fresh: 4 }

export function DataHealth() {
  const health = useHealth()
  const data = useDataHealth()
  const runs = useIngestionRuns(15)
  const [city, setCity] = useState('lahore')
  const weather = useWeather(city)
  const [onlyScope, setOnlyScope] = useState(true)
  const [onlyBehind, setOnlyBehind] = useState(false)
  const catalog = useCatalogOverview()
  const commodities = useCommodities()
  const sourceName = (code: string) => catalog.data?.sources.find((x) => x.code === code)?.name ?? code.toUpperCase()
  const cName = (code: string) => commodities.data?.find((c) => c.code === code)?.name_en ?? titleCase(code)
  const series = (data.data?.series ?? [])
    .filter((x) => !onlyScope || SCOPE_CITIES.some((c) => x.market === `${c}_amis`))
    .filter((x) => !onlyBehind || x.status !== 'fresh')
    .sort((a, b) => SEVERITY[a.status] - SEVERITY[b.status] || (b.age_days ?? -1) - (a.age_days ?? -1))

  return (
    <div className="space-y-4">
      <PageHeader title="Data health" intro="How fresh each source is, what the collection jobs did recently, and whether the forecasting service is up." />
      <p className="-mt-3 text-xs text-muted">Fresh = published within the expected time · Delayed = later than expected · Stale = too old to call current.</p>

      <Card aria-labelledby="svc-h">
        <h2 id="svc-h" className="mb-2 text-base font-semibold">Services</h2>
        {health.isLoading && <Loading lines={2} />}
        {health.isError && <ErrorState error={health.error} onRetry={() => health.refetch()} />}
        {health.data && (
          <ul className="grid gap-3 sm:grid-cols-3">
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
          <Table caption="Source freshness" head={['Source', 'Latest data', 'Status']} align={['left', 'right', 'right']}
            rows={data.data.sources.map((s) => [<span className="font-medium">{sourceName(s.source)}</span>, formatDate(s.latest_observation_date), <FreshnessPill status={s.status} ageDays={s.age_days} />])} />
        )}
      </Card>

      <Card aria-labelledby="series-h">
        <div className="mb-2 flex flex-wrap items-center justify-between gap-2">
          <h2 id="series-h" className="text-base font-semibold">Price series</h2>
          <div className="flex flex-wrap gap-x-4 gap-y-1 text-sm">
            <label className="flex items-center gap-2"><input type="checkbox" checked={onlyBehind} onChange={(e) => setOnlyBehind(e.target.checked)} />Only series that are behind</label>
            <label className="flex items-center gap-2"><input type="checkbox" checked={onlyScope} onChange={(e) => setOnlyScope(e.target.checked)} />Only Lahore, Faisalabad, Multan AMIS</label>
          </div>
        </div>
        {data.data && (
          <div className="max-h-96 overflow-auto">
            {series.length === 0 ? <EmptyState title={onlyBehind ? 'Every series is fresh' : 'No series'} /> : (
              <Table className="min-w-[600px]" caption="Series freshness" head={['Commodity', 'Market', 'Type', 'Latest', 'Status']} align={['left', 'left', 'left', 'right', 'right']}
                rows={series.map((s) => [<span className="font-medium">{cName(s.commodity)}</span>, titleCase(s.market.replace(/_amis$/, '')) + (s.market.endsWith('_amis') ? ' (AMIS)' : ''),
                  titleCase(s.price_type), formatDate(s.latest_observation_date), <FreshnessPill status={s.status} ageDays={s.age_days} />])} />
            )}
          </div>
        )}
      </Card>

      <Card aria-labelledby="runs-h">
        <h2 id="runs-h" className="mb-2 text-base font-semibold">Recent collection runs</h2>
        {runs.isLoading && <Loading lines={4} />}
        {runs.isError && <ErrorState error={runs.error} onRetry={() => runs.refetch()} />}
        {runs.data && (runs.data.runs.length === 0 ? <EmptyState title="No runs recorded yet" /> : (
          <div className="max-h-96 overflow-auto">
            <Table className="min-w-[680px]" caption="Ingestion runs" head={['Started', 'Job', 'Status', 'New', 'Updated', 'Rejected', 'Note']} align={['left', 'left', 'left', 'right', 'right', 'right', 'left']}
              rows={runs.data.runs.map((r) => [formatDateTime(r.started_at), r.job_name, <RunStatusPill status={r.status} />,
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
    <li className="rounded-card border border-border bg-surface p-3">
      <div className="flex items-start justify-between gap-2">
        <p className="font-medium">{name}</p>
        <StatusPill tone={ok ? 'good' : 'warn'}>{ok ? 'OK' : 'Attention'}</StatusPill>
      </div>
      <p className="mt-1 text-xs text-muted">{detail}</p>
    </li>
  )
}
