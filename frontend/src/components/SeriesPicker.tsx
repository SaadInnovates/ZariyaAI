import { useCities, useCommodities } from '../api/hooks'
import { SCOPE_CITIES, SCOPE_COMMODITIES } from '../lib/scope'
import { Segmented, UrduName } from './ui'

/** Commodity picker (native select: best on phones) with the Urdu name beside it, and the city as a segmented
 *  control (three cities: one tap, no dropdown).
 *  `scopeOnly` limits the lists to the 21 forecast series (ADR-0012). */
export function SeriesPicker({ commodity, city, onChange, scopeOnly = false }: {
  commodity: string; city: string; onChange: (patch: Partial<{ commodity: string; city: string }>) => void; scopeOnly?: boolean
}) {
  const commodities = useCommodities()
  const cities = useCities()
  const cList = (commodities.data ?? []).filter((c) => !scopeOnly || SCOPE_COMMODITIES.includes(c.code))
  const cityList = (cities.data ?? []).filter((c) => SCOPE_CITIES.includes(c.code))
    .sort((a, b) => SCOPE_CITIES.indexOf(a.code) - SCOPE_CITIES.indexOf(b.code))
  const selectedC = cList.find((c) => c.code === commodity)
  const selectedCity = cityList.find((c) => c.code === city)
  const selectCls = 'mt-1 w-full rounded-md border border-border bg-surface px-3 py-2 text-base focus:border-primary'

  return (
    <div className="grid items-start gap-3 sm:grid-cols-2" aria-busy={commodities.isLoading || cities.isLoading}>
      <label className="block text-sm font-medium">
        <span className="flex items-baseline justify-between gap-2">Commodity <UrduName text={selectedC?.name_ur} className="text-base font-normal" /></span>
        <select className={selectCls} value={commodity} onChange={(e) => onChange({ commodity: e.target.value })}>
          {!cList.some((c) => c.code === commodity) && <option value={commodity}>{commodity}</option>}
          {cList.map((c) => <option key={c.code} value={c.code}>{c.name_en}</option>)}
        </select>
      </label>
      <div className="text-sm font-medium">
        <span className="flex items-baseline justify-between gap-2">City (AMIS mandi) <UrduName text={selectedCity?.name_ur} className="text-base font-normal" /></span>
        <div className="mt-1">
          <Segmented full label="City" value={city} onChange={(c) => onChange({ city: c })}
            options={(cityList.length ? cityList : [{ code: city, name_en: city }]).map((c) => ({ value: c.code, label: c.name_en }))} />
        </div>
      </div>
      {(commodities.isError || cities.isError) && <p role="alert" className="text-sm text-stale sm:col-span-2">Could not load the commodity list.</p>}
    </div>
  )
}
