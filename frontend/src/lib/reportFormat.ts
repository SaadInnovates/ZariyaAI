// Helpers for the market report charts (kept out of component files for fast refresh).

import { formatSignedPct } from './format'

/** Signed percentage for the report tables; the formatting itself lives in lib/format. */
export const pct = formatSignedPct

/** Diverging cell colour: blue for positive, slate for negative, transparent near zero. `scale` = value of full colour. */
export function heat(v: number | null | undefined, scale: number): string | undefined {
  if (v == null) return undefined
  const d = Math.max(-1, Math.min(1, v / scale))
  return d >= 0 ? `rgb(29 95 174 / ${0.06 + d * 0.84})` : `rgb(83 97 115 / ${0.06 + -d * 0.5})`
}
export const darkText = (v: number | null | undefined, scale: number) => v != null && v / scale > 0.55
