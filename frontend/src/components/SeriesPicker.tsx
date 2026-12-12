import { useCities, useCommodities } from '../api/hooks'
import { byFeatured, SCOPE_CITIES } from '../lib/scope'
import { Segmented, UrduName } from './ui'

/** Commodity picker (native select: best on phones) with the Urdu name beside it, and the city as a segmented
 *  control (three cities: one tap, no dropdown).
 *  `scopeOnly` limits the list to forecast-enabled commodities (catalog flag, ADR-0015). */
export function SeriesPicker({ commodity, city, onChange, scopeOnly = false }: {
  commodity: string; city: string; onChange: (patch: Partial<{ commodity: string; city: string }>) => void; scopeOnly?: boolean
}) {
  const commodities = useCommodities()
  const cities = useCities()
  const cList = (commodities.data ?? []).filter((c) => !scopeOnly || c.forecast_enabled).sort(byFeatured)
  const cityList = (cities.data ?? []).filter((c) => SCOPE_CITIES.includes(c.code))
    .sort((a, b) => SCOPE_CITIES.indexOf(a.code) - SCOPE_CITIES.indexOf(b.code))
  const selectedC = cList.find((c) => c.code === commodity)
  const selectedCity = cityList.find((c) => c.code === city)
  const selectCls = 'field mt-1.5 text-base'

  return (
    <div className="grid items-start gap-4 sm:grid-cols-2" aria-busy={commodities.isLoading || cities.isLoading}>
      <label className="block text-sm font-medium">
        <span className="flex items-baseline justify-between gap-2">Commodity <UrduName text={selectedC?.name_ur} className="text-base font-normal" /></span>
        <select className={selectCls} value={commodity} onChange={(e) => onChange({ commodity: e.target.value })}>
          {!cList.some((c) => c.code === commodity) && <option value={commodity}>{commodity}</option>}
          {cList.map((c) => <option key={c.code} value={c.code}>{c.name_en}</option>)}
        </select>
      </label>
      <div className="text-sm font-medium">
        <span className="flex items-baseline justify-between gap-2">City (AMIS mandi) <UrduName text={selectedCity?.name_ur} className="text-base font-normal" /></span>
        <div className="mt-1.5">
          <Segmented full label="City" value={city} onChange={(c) => onChange({ city: c })}
            options={(cityList.length ? cityList : [{ code: city, name_en: city }]).map((c) => ({ value: c.code, label: c.name_en }))} />
        </div>
      </div>
      {(commodities.isError || cities.isError) && <p role="alert" className="text-sm text-stale sm:col-span-2">Could not load the commodity list.</p>}
    </div>
  )
}
