// Series colours avoid amber (= forecast), green/red (= status) and purple: a line's colour never suggests a meaning
// it lacks. Values mirror the tokens in index.css (Recharts needs literal colours). At most six coloured series (Compare); other charts use up to four.
export const C = {
  primary: '#1d5fae', primaryDeep: '#0f3a6b', forecast: '#b7791f', forecastText: '#8a5a12', grid: '#dde3ea', muted: '#536173', axisLine: '#c3ccd7', below: '#b9cde8',
  series: ['#1d5fae', '#0b7a8f', '#3d4a5c', '#8794a5', '#2f7fb3', '#5f7323'],   // --color-series-1..6
}
/** 12 px muted tick labels, no tick marks; the unit goes in the chart title, never in a rotated axis title. */
export const axis = { stroke: C.axisLine, tick: { fill: C.muted, fontSize: 12 }, tickLine: false }
// one tooltip look everywhere: a floating layer (the only charts element with a shadow)
export const tip = {
  contentStyle: { borderRadius: 8, border: '1px solid #dde3ea', boxShadow: '0 8px 24px -6px rgb(20 32 48 / 0.18)', padding: '8px 12px', fontSize: 13, fontVariantNumeric: 'tabular-nums' },
  labelStyle: { color: '#142030', fontWeight: 600, marginBottom: 2 },
  itemStyle: { padding: 0 },
  cursor: { stroke: '#c3ccd7', strokeWidth: 1 },
}
export const legend = { iconType: 'plainline' as const, wrapperStyle: { fontSize: 13, color: '#536173' } }
