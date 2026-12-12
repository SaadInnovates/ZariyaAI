// A small, consistent icon set: 20 px grid, 1.6 px stroke, round joins. Icons are decorative (aria-hidden):
// the text label next to each one carries the meaning.
import type { ReactNode, SVGProps } from 'react'

function Icon({ children, size = 18, ...rest }: SVGProps<SVGSVGElement> & { size?: number; children: ReactNode }) {
  return (
    <svg width={size} height={size} viewBox="0 0 20 20" fill="none" stroke="currentColor" strokeWidth={1.6}
      strokeLinecap="round" strokeLinejoin="round" aria-hidden focusable="false" {...rest}>
      {children}
    </svg>
  )
}

type P = SVGProps<SVGSVGElement> & { size?: number }

/** Today: the sun on the horizon (the trader checks before the mandi opens). */
export const IconToday = (p: P) => <Icon {...p}><path d="M2.5 14.5h15" /><path d="M5.5 14.5a4.5 4.5 0 0 1 9 0" /><path d="M10 4.5v2M4.2 7.2l1.3 1.3M15.8 7.2l-1.3 1.3" /></Icon>
/** Explorer: a price line over time. */
export const IconExplorer = (p: P) => <Icon {...p}><path d="M3 16.5h14" /><path d="m3.5 12.5 3.5-4 3 2.5 3.5-5 3 3" /></Icon>
/** Analytics: monthly pattern (bars around the average). */
export const IconAnalytics = (p: P) => <Icon {...p}><path d="M3 10h14" strokeDasharray="1.5 2" /><path d="M5 10V6M8.3 10V4.5M11.7 10v3.5M15 10v5" /></Icon>
/** Compare: two series. */
export const IconCompare = (p: P) => <Icon {...p}><path d="m3 13 4-4 3 2 7-6" /><path d="m3 16 5-3 3 1.5 6-3.5" opacity=".55" /></Icon>
/** Forecast: an observed line that continues as a dashed one. */
export const IconForecast = (p: P) => <Icon {...p}><path d="m2.5 14 3.5-3.5 3 2" /><path d="m9 12.5 2.5-3 2 1 3.5-4.5" strokeDasharray="1.8 2.2" /></Icon>
/** Assistant: a question in a speech shape. */
export const IconAssistant = (p: P) => <Icon {...p}><path d="M4 4.5h12a1 1 0 0 1 1 1v7a1 1 0 0 1-1 1H9l-3.5 3v-3H4a1 1 0 0 1-1-1v-7a1 1 0 0 1 1-1Z" /><path d="M7 8.5h6M7 11h3.5" /></Icon>
/** Data health: a pulse. */
export const IconHealth = (p: P) => <Icon {...p}><path d="M2.5 10.5h3.5l2-4.5 3.5 8 2-3.5h4" /></Icon>
/** Administration: settings sliders. */
export const IconAdmin = (p: P) => <Icon {...p}><path d="M4 5.5h12M4 10h12M4 14.5h12" /><circle cx="7.5" cy="5.5" r="1.6" fill="var(--color-surface)" /><circle cx="12.5" cy="10" r="1.6" fill="var(--color-surface)" /><circle cx="8.5" cy="14.5" r="1.6" fill="var(--color-surface)" /></Icon>
export const IconMenu = (p: P) => <Icon {...p}><path d="M3.5 6h13M3.5 10h13M3.5 14h13" /></Icon>
export const IconClose = (p: P) => <Icon {...p}><path d="m5 5 10 10M15 5 5 15" /></Icon>
export const IconExternal = (p: P) => <Icon {...p}><path d="M11.5 4.5h4v4" /><path d="m15.5 4.5-7 7" /><path d="M14 11.5v3a1 1 0 0 1-1 1H5.5a1 1 0 0 1-1-1V7a1 1 0 0 1 1-1h3" /></Icon>
export const IconTable = (p: P) => <Icon {...p}><rect x="3" y="4" width="14" height="12" rx="1.5" /><path d="M3 8h14M3 12h14M8 8v8" /></Icon>
export const IconChart = (p: P) => <Icon {...p}><path d="M3 16.5h14" /><path d="m3.5 12.5 3.5-4 3 2.5 3.5-5 3 3" /></Icon>
export const IconSend = (p: P) => <Icon {...p}><path d="M10 16V4.5M5 9l5-5 5 5" /></Icon>
export const IconRetry = (p: P) => <Icon {...p}><path d="M15.5 10a5.5 5.5 0 1 1-1.6-3.9" /><path d="M15.5 3.5v3h-3" /></Icon>
export const IconInfo = (p: P) => <Icon {...p}><circle cx="10" cy="10" r="7" /><path d="M10 9v4.5M10 6.6v.1" /></Icon>
/** Movers: one arrow up, one down. */
export const IconMovers = (p: P) => <Icon {...p}><path d="M6 15.5v-11M3 7.5l3-3 3 3" /><path d="M14 4.5v11M11 12.5l3 3 3-3" /></Icon>
/** Report: a page with a small chart. */
export const IconReport = (p: P) => <Icon {...p}><rect x="4" y="2.5" width="12" height="15" rx="1.5" /><path d="M7 14v-2.5M10 14V8.5M13 14v-4" /><path d="M7 5.5h6" /></Icon>
