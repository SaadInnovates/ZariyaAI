// The forecast scope comes from the catalog API (`forecast_enabled`, ADR-0015). These 7 "core" commodities
// (ADR-0012 §8) are only an ordering hint: they are listed first in pickers and on the landing field.
export const FEATURED_COMMODITIES = ['onion', 'tomato', 'potato', 'rice_basmati_super', 'rice_irri', 'sugar', 'wheat']
const rank = (code: string) => (FEATURED_COMMODITIES.includes(code) ? FEATURED_COMMODITIES.indexOf(code) : FEATURED_COMMODITIES.length)
/** Featured commodities first, then the rest by English name. */
export function byFeatured<T extends { code: string; name_en: string }>(a: T, b: T): number {
  return rank(a.code) - rank(b.code) || a.name_en.localeCompare(b.name_en)
}
export const SCOPE_CITIES = ['lahore', 'faisalabad', 'multan']
export const marketOf = (city: string) => `${city}_amis`
export const cityOf = (market: string) => market.replace(/_amis$/, '')

export const DATA_CREDITS = [
  { name: 'AMIS Punjab', what: 'wholesale mandi prices', often: 'Daily', url: 'http://www.amis.pk/' },
  { name: 'Pakistan Bureau of Statistics', what: 'weekly retail prices (SPI)', often: 'Weekly', url: 'https://www.pbs.gov.pk/price-statistics/' },
  { name: 'Open-Meteo.com', what: 'weather data (CC BY 4.0), a forecasting input only', often: 'Daily', url: 'https://open-meteo.com/' },
]
