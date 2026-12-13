import { useCatalogOverview, useModels } from '../api/hooks'
import { IconExternal } from '../components/icons'
import { Card, EmptyState, ErrorState, Loading, PageHeader, PanelHeader, Stat, StatGrid, StatusPill, Table } from '../components/ui'
import { FORECAST_MODEL_NAME, modelFamilyLabel, modelRelease } from '../lib/brand'
import { formatCount, formatDate, formatDateTime } from '../lib/format'

const STAGE_TONE: Record<string, 'good' | 'info' | 'neutral'> = { production: 'good', staging: 'info', candidate: 'info' }

/** Read-only summary (ADR-0009). All edits happen in Django Admin, which requires a staff login (APP-07).
 *  Internal model identifiers are shown only there; this page uses the product's own model names. */
export function AdminOverview() {
  const cat = useCatalogOverview()
  const models = useModels()
  const n = { format: formatCount }

  return (
    <div className="space-y-5">
      <PageHeader title="Administration" intro="A read-only overview. Catalogue edits, source settings and user accounts are managed in Django Admin, which needs a staff login.">
        <a href="/admin/" className="btn btn-primary">Open Django Admin<IconExternal size={16} /></a>
      </PageHeader>

      {cat.isLoading && <Card><Loading lines={4} /></Card>}
      {cat.isError && <ErrorState error={cat.error} onRetry={() => cat.refetch()} />}
      {cat.data && (
        <>
          <StatGrid>
            <Stat label="Commodities" value={cat.data.commodities.active} sub={`active of ${cat.data.commodities.total}`} />
            <Stat label="Markets" value={cat.data.markets.active} sub={`${cat.data.cities} cities`} />
            <Stat label="Wholesale prices" value={n.format(cat.data.price_observations.wholesale ?? 0)} sub={`retail: ${n.format(cat.data.price_observations.retail ?? 0)}`} />
            <Stat label="Weather days" value={n.format(cat.data.weather_days)} sub={`${cat.data.forecast_runs} forecast runs`} />
          </StatGrid>
          <Card aria-labelledby="adm-src-h">
            <PanelHeader id="adm-src-h" title="Sources" />
            <div className="overflow-x-auto">
              <Table caption="Sources" head={['Code', 'Name', 'Active', 'Latest price']} align={['left', 'left', 'left', 'right']}
                rows={cat.data.sources.map((s) => [<code className="text-[0.8125rem]">{s.code}</code>, s.name,
                  s.is_active ? <StatusPill tone="good">Active</StatusPill> : <StatusPill tone="neutral">Inactive</StatusPill>, formatDate(s.latest_observation_date)])} />
            </div>
          </Card>
        </>
      )}

      <Card aria-labelledby="adm-models-h">
        <PanelHeader id="adm-models-h" title="Forecast model versions" sub="Only a version that passes the promotion gate is served." />
        {models.isLoading && <Loading lines={3} />}
        {models.isError && <ErrorState error={models.error} onRetry={() => models.refetch()} />}
        {models.data && (models.data.models.length === 0
          ? <EmptyState title="No model has been registered yet">Versions appear here after a training run, the registry sync and the promotion gate.</EmptyState>
          : <div className="overflow-x-auto"><Table className="min-w-[640px]" caption="Model versions" head={['Model', 'Stage', 'Type', 'Trained to', 'Promoted']}
              // a foundation model is pretrained elsewhere: it has no training cut-off on our prices
              rows={models.data.models.map((m) => [
                <span><span className="font-medium">{FORECAST_MODEL_NAME}</span><span className="block text-xs text-muted">{modelRelease(m.version)}</span></span>,
                <StatusPill tone={STAGE_TONE[m.stage] ?? 'neutral'}>{m.stage.charAt(0).toUpperCase() + m.stage.slice(1)}</StatusPill>,
                modelFamilyLabel(m.family), m.family === 'foundation' ? 'pretrained' : m.family === 'ensemble' ? `pretrained + tuned to ${formatDate(m.trained_until)}` : formatDate(m.trained_until), formatDateTime(m.promoted_at),
              ])} /></div>)}
      </Card>
    </div>
  )
}
