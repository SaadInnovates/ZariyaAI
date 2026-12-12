// Static fallback of the price field (no WebGL, or before the 3D code has loaded): the same series drawn as a
// ridgeline, back rows first, each front row hiding the one behind it.
import type { FieldRow } from './fieldData'

const W = 1200
const H = 420
const LEFT = 150
const SPAN = 960
const PITCH = 46
const SCALE = 78

export function FieldSvg({ rows, weeks, highlight }: { rows: FieldRow[] | null; weeks: number; highlight: number | null }) {
  const list = rows ?? Array.from({ length: 6 }, (_, i) => ({ id: `p${i}`, name: '', heights: Array<number | null>(weeks).fill(0.16), forecast: [], dates: [] as string[] }))
  const n = list.length
  const x = (i: number, row: number) => LEFT - row * 14 + (i / Math.max(1, weeks - 1)) * SPAN
  const base = (row: number) => H - 40 - row * PITCH
  return (
    <svg viewBox={`0 0 ${W} ${H}`} preserveAspectRatio="xMidYMax slice" className="h-full w-full" aria-hidden focusable="false">
      {[...list].map((r, row) => ({ r, row })).reverse().map(({ r, row }) => {
        const b = base(row)
        let line = ''
        let area = ''
        let open = false
        r.heights.forEach((h, i) => {
          if (h == null) { open = false; return }
          const px = x(i, row).toFixed(1), py = (b - h * SCALE).toFixed(1)
          line += `${open ? 'L' : 'M'}${px},${py} `
          open = true
        })
        area = `M${x(0, row)},${b} ` + r.heights.map((h, i) => `L${x(i, row).toFixed(1)},${(b - (h ?? 0) * SCALE).toFixed(1)}`).join(' ') + ` L${x(weeks - 1, row)},${b} Z`
        const dim = highlight != null && highlight !== row
        const last = r.heights.reduce<number>((acc, h, i) => (h != null ? i : acc), -1)
        const step = SPAN / Math.max(1, weeks - 1)
        const fc = last >= 0 && 'forecast' in r && r.forecast.length && r.dates[0]
          ? [`M${x(last, row)},${b - (r.heights[last] ?? 0) * SCALE}`, ...r.forecast.map((f) => {
              const wk = (Date.parse(f.week) - Date.parse(r.dates[0])) / (7 * 86_400_000)
              return `L${(LEFT - row * 14 + wk * step).toFixed(1)},${(b - f.height * SCALE).toFixed(1)}`
            })].join(' ')
          : ''
        return (
          <g key={r.id} opacity={dim ? 0.4 : 1}>
            <path d={area} fill="#122237" />
            <path d={line} fill="none" stroke={highlight === row ? '#ffffff' : '#d3e1f3'} strokeOpacity={highlight === row ? 1 : 0.75} strokeWidth={1.4} />
            {fc && <path d={fc} fill="none" stroke="#e2a64b" strokeWidth={1.6} strokeDasharray="5 4" />}
            {r.name && <text x={x(0, row) - 12} y={b - 4} textAnchor="end" fill="#9fb2c9" fontSize={14}>{r.name}</text>}
          </g>
        )
      })}
      {n === 0 && null}
    </svg>
  )
}
