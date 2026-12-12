// Series colours avoid amber (= forecast) and green/red (= status): a line's colour never suggests a meaning it lacks.
// Values mirror the tokens in index.css (Recharts needs literal colours).
export const C = {
  primary: '#1d5fae', primaryDeep: '#0f3a6b', forecast: '#b7791f', grid: '#e6eaef', muted: '#536173', axisLine: '#c3ccd7', below: '#b9cde8',
  series: ['#1d5fae', '#3f4d5f', '#2a7d8c', '#8a4b7a', '#6b8fb8', '#9a7b4f'],
}
export const axis = { stroke: C.axisLine, tick: { fill: C.muted, fontSize: 12 }, tickLine: false }
// one tooltip look everywhere: a floating layer (the only charts element with a shadow)
export const tip = {
  contentStyle: { borderRadius: 8, border: '1px solid #dde3ea', boxShadow: '0 8px 24px -6px rgb(20 32 48 / 0.18)', padding: '8px 12px', fontSize: 13, fontVariantNumeric: 'tabular-nums' },
  labelStyle: { color: '#142030', fontWeight: 600, marginBottom: 2 },
  itemStyle: { padding: 0 },
  cursor: { stroke: '#c3ccd7', strokeWidth: 1 },
}
export const legend = { iconType: 'plainline' as const, wrapperStyle: { fontSize: 13, color: '#536173' } }
