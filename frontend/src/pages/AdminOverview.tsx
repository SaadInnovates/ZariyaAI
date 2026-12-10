import { useCatalogOverview, useModels } from '../api/hooks'
import { Card, ErrorState, Loading, PageHeader, Stat, Table } from '../components/ui'
import { formatDate, formatDateTime } from '../lib/format'

/** Read-only summary (ADR-0009). All edits happen in Django Admin, which requires a staff login (APP-07). */
export function AdminOverview() {
  const cat = useCatalogOverview()
  const models = useModels()
  const n = new Intl.NumberFormat('en-PK')

  return (
    <div className="space-y-4">
      <PageHeader title="Administration" intro="A read-only overview. Catalog edits, source settings and user accounts are managed in Django Admin (staff login).">
        <a href="/admin/" className="rounded-md bg-primary px-4 py-2 text-sm font-medium text-white hover:bg-primary-strong">Open Django Admin</a>
      </PageHeader>

      {cat.isLoading && <Card><Loading lines={4} /></Card>}
      {cat.isError && <ErrorState error={cat.error} onRetry={() => cat.refetch()} />}
      {cat.data && (
        <>
          <div className="grid grid-cols-2 gap-2 sm:grid-cols-4">
            <Stat label="Commodities" value={cat.data.commodities.active} sub={`active of ${cat.data.commodities.total}`} />
            <Stat label="Markets" value={cat.data.markets.active} sub={`${cat.data.cities} cities`} />
            <Stat label="Wholesale prices" value={n.format(cat.data.price_observations.wholesale ?? 0)} sub={`retail: ${n.format(cat.data.price_observations.retail ?? 0)}`} />
            <Stat label="Weather days" value={n.format(cat.data.weather_days)} sub={`${cat.data.forecast_runs} forecast runs`} />
          </div>
          <Card>
            <h2 className="mb-2 text-base font-semibold">Sources</h2>
            <Table caption="Sources" head={['Code', 'Name', 'Active', 'Latest price']}
              rows={cat.data.sources.map((s) => [s.code, s.name, s.is_active ? 'yes' : 'no', formatDate(s.latest_observation_date)])} />
          </Card>
        </>
      )}

      <Card>
        <h2 className="mb-2 text-base font-semibold">Model versions</h2>
        {models.isLoading && <Loading lines={3} />}
        {models.isError && <ErrorState error={models.error} onRetry={() => models.refetch()} />}
        {models.data && (models.data.models.length === 0
          ? <p className="text-sm text-muted">No model has been registered yet. Models appear here after a Colab run, `sync_model_registry` and the promotion gate.</p>
          : <div className="overflow-x-auto"><Table caption="Model versions" head={['Model', 'Stage', 'Type', 'Trained to', 'Promoted', 'Data snapshot']}
              // a foundation model is pretrained elsewhere: it has no training cut-off on our prices
              rows={models.data.models.map((m) => [`${m.name} ${m.version}`, m.stage, m.family, m.family === 'foundation' ? 'pretrained' : formatDate(m.trained_until), formatDateTime(m.promoted_at), m.data_snapshot || '—'])} /></div>)}
      </Card>
    </div>
  )
}
