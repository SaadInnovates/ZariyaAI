// Helpers for the market report charts (kept out of component files for fast refresh).

import { formatSignedPct } from './format'

/** Signed percentage for the report tables; the formatting itself lives in lib/format. */
export const pct = formatSignedPct

/** Diverging cell colour in steps of the heat tokens: pink (heat-up-1..5) above zero, grey (heat-down-1..4) below,
 *  near zero almost white. `scale` = the value that gets the full colour. */
export function heat(v: number | null | undefined, scale: number): string | undefined {
  if (v == null) return undefined
  const d = Math.max(-1, Math.min(1, v / scale))
  if (d >= 0) return `var(--color-heat-up-${Math.min(5, 1 + Math.floor(d * 5))})`
  return `var(--color-heat-down-${Math.min(4, 1 + Math.floor(-d * 4))})`
}
// Navy text on every heat step: it is 5.2:1 even on full pink, where white would be only 3.3:1.
