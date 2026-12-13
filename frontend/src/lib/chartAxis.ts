// Shared axis logic for every chart (redesign brief, phase 4): round ticks (1, 2, 2.5, 5 x 10^n), 4-6 of them, and date
// ticks on the first point of a month. Recharts' own "auto" ticks land on values like 37.5 or dates like "3 Jan".

const STEPS = [1, 2, 2.5, 5, 10]

/** A round step so that [min, max] is covered by about `target` intervals. */
function niceStep(span: number, target: number): number {
  const raw = span / target
  const mag = 10 ** Math.floor(Math.log10(raw))
  return (STEPS.find((s) => s * mag >= raw) ?? 10) * mag
}

/** Domain and ticks for a value axis: 4-6 round ticks that enclose every value. `zero`: start at 0 (bars). */
export function niceAxis(values: Array<number | null | undefined>, { zero = false, target = 4 } = {}): { domain: [number, number]; ticks: number[] } {
  const v = values.filter((x): x is number => x != null && Number.isFinite(x))
  if (!v.length) return { domain: [0, 1], ticks: [0, 1] }
  let lo = Math.min(...v), hi = Math.max(...v)
  if (zero) lo = Math.min(0, lo)
  if (lo === hi) { hi += Math.abs(hi) * 0.1 || 1; lo -= zero ? 0 : Math.abs(lo) * 0.1 || 1 }
  const step = niceStep(hi - lo, target)
  const start = Math.floor(lo / step) * step, end = Math.ceil(hi / step) * step
  const ticks: number[] = []
  for (let t = start; t <= end + step / 1e6; t += step) ticks.push(Number(t.toFixed(10)))
  return { domain: [start, end], ticks }
}

const MON = ['Jan', 'Feb', 'Mar', 'Apr', 'May', 'Jun', 'Jul', 'Aug', 'Sep', 'Oct', 'Nov', 'Dec']

/** The x values (ISO dates, sorted) that open a month, thinned to at most `max` ticks on a round month stride. */
export function monthTicks(xs: string[], max = 6): string[] {
  const firsts: string[] = []
  let prev = ''
  for (const x of xs) {
    const ym = x.slice(0, 7)
    if (ym !== prev) { if (prev) firsts.push(x); prev = ym }   // the first month is usually partial: no tick
  }
  const stride = [1, 2, 3, 6, 12, 24, 36, 60].find((s) => Math.ceil(firsts.length / s) <= max) ?? 120
  // keep months on the stride counted from January, so ticks read Jan, Apr, Jul, Oct (not Feb, May ...)
  return firsts.filter((x) => (Number(x.slice(5, 7)) - 1) % Math.min(stride, 12) === 0 && (stride <= 12 || Number(x.slice(0, 4)) % (stride / 12) === 0))
}

/** Tick label for a month tick: "Mar", with the year on January and on the first tick ("Jan 2026"). */
export function monthTickLabel(ticks: string[]) {
  return (x: string) => {
    const m = Number(x.slice(5, 7)), y = x.slice(0, 4)
    return m === 1 || x === ticks[0] ? `${MON[m - 1]} ${y}` : MON[m - 1]
  }
}

/** Vertical nudges (px) so the end labels of several lines do not overlap: at least `gap` px apart. */
export function endLabelOffsets(last: Record<string, number | null>, domain: [number, number], plotHeight: number, gap = 15): Record<string, number> {
  const pxPer = plotHeight / (domain[1] - domain[0] || 1)
  const items = Object.entries(last).filter((e): e is [string, number] => e[1] != null)
    .map(([k, v]) => ({ k, y: (domain[1] - v) * pxPer })).sort((a, b) => a.y - b.y)
  const out: Record<string, number> = {}
  let floor = -Infinity
  for (const it of items) {
    const y = Math.max(it.y, floor + gap)
    out[it.k] = y - it.y
    floor = y
  }
  return out
}
