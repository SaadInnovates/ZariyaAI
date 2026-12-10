// The forecasting scope (ADR-0012 §8): 7 commodities x the AMIS markets of Lahore, Faisalabad and Multan.
// Shown as picker defaults; names and markets themselves always come from the catalog API.
export const SCOPE_COMMODITIES = ['onion', 'tomato', 'potato', 'rice_basmati_super', 'rice_irri', 'sugar', 'wheat']
export const SCOPE_CITIES = ['lahore', 'faisalabad', 'multan']
export const marketOf = (city: string) => `${city}_amis`
export const cityOf = (market: string) => market.replace(/_amis$/, '')

export const DATA_CREDITS = [
  { name: 'AMIS Punjab', what: 'wholesale mandi prices', often: 'Daily', url: 'http://www.amis.pk/' },
  { name: 'Pakistan Bureau of Statistics', what: 'weekly retail prices (SPI)', often: 'Weekly', url: 'https://www.pbs.gov.pk/price-statistics/' },
  { name: 'Open-Meteo.com', what: 'weather data (CC BY 4.0), a forecasting input only', often: 'Daily', url: 'https://open-meteo.com/' },
]
