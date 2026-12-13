// Owner palette: pink and navy and their tints. Series colours avoid amber (= forecast) and green/red (= status): a
// line's colour never suggests a meaning it lacks. Values mirror the tokens in index.css (Recharts needs literal colours). At most six coloured series (Compare); other charts use up to four.
export const C = {
  primary: '#ff3d8b', primaryDeep: '#0f183d', ink: '#0f183d', forecast: '#b7791f', forecastText: '#8a5a12', grid: '#e2e3e8', muted: '#525973', axisLine: '#c5c8d0', below: '#c1c3cd',
  series: ['#ff3d8b', '#0f183d', '#7b8094', '#ff87b7', '#444b68', '#ffa8cb'],   // --color-series-1..6
}
/** 12 px muted tick labels, no tick marks; the unit goes in the chart title, never in a rotated axis title. */
export const axis = { stroke: C.axisLine, tick: { fill: C.muted, fontSize: 12 }, tickLine: false }
// one tooltip look everywhere: a floating layer (the only charts element with a shadow)
export const tip = {
  contentStyle: { borderRadius: 8, border: '1px solid #e2e3e8', boxShadow: '0 8px 24px -6px rgb(15 24 61 / 0.18)', padding: '8px 12px', fontSize: 13, fontVariantNumeric: 'tabular-nums' },
  labelStyle: { color: '#0f183d', fontWeight: 600, marginBottom: 2 },
  itemStyle: { padding: 0 },
  cursor: { stroke: '#c5c8d0', strokeWidth: 1 },
}
export const legend = { iconType: 'plainline' as const, wrapperStyle: { fontSize: 13, color: '#525973' } }
