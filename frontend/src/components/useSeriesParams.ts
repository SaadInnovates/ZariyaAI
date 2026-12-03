import { useSearchParams } from 'react-router'
import { marketOf } from '../lib/scope'

/** Series selection lives in the URL (?commodity=&city=) so every view can be bookmarked and shared. */
export function useSeriesParams(defaults = { commodity: 'tomato', city: 'lahore' }) {
  const [params, setParams] = useSearchParams()
  const commodity = params.get('commodity') || defaults.commodity
  const city = params.get('city') || defaults.city
  const set = (patch: Partial<{ commodity: string; city: string }>) => {
    const next = new URLSearchParams(params)
    for (const [k, v] of Object.entries(patch)) if (v) next.set(k, v)
    setParams(next, { replace: true })
  }
  return { commodity, city, market: marketOf(city), set }
}
