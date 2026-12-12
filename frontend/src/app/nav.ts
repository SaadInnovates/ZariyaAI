// Main navigation (APP-04 pages), grouped by what the user is doing: reading prices, looking ahead, checking the system.
import { IconAdmin, IconAnalytics, IconAssistant, IconCompare, IconExplorer, IconForecast, IconHealth, IconMovers, IconReport, IconToday } from '../components/icons'

export type NavItem = { to: string; label: string; icon: typeof IconToday; hint: string }

export const NAV_GROUPS: Array<{ label: string; items: NavItem[] }> = [
  {
    label: 'Prices',
    items: [
      { to: '/dashboard', label: 'Today', icon: IconToday, hint: "Today's rate in each mandi" },
      { to: '/explorer', label: 'Explorer', icon: IconExplorer, hint: 'Price history of one series' },
      { to: '/movers', label: 'Movers', icon: IconMovers, hint: 'Biggest price changes in a city' },
      { to: '/analytics', label: 'Analytics', icon: IconAnalytics, hint: 'Trends and seasonal pattern' },
      { to: '/report', label: 'Market report', icon: IconReport, hint: 'Crop calendar, storage, growth and risk' },
      { to: '/compare', label: 'Compare', icon: IconCompare, hint: 'Cities or commodities side by side' },
    ],
  },
  {
    label: 'Outlook',
    items: [
      { to: '/forecasting', label: 'Forecasts', icon: IconForecast, hint: '1, 2 and 4 weeks ahead' },
      { to: '/assistant', label: 'Assistant', icon: IconAssistant, hint: 'Ask about prices in English or Urdu' },
    ],
  },
  {
    label: 'System',
    items: [
      { to: '/data-health', label: 'Data health', icon: IconHealth, hint: 'Freshness of every source' },
      { to: '/admin-overview', label: 'Admin', icon: IconAdmin, hint: 'Read-only catalogue overview' },
    ],
  },
]

export const NAV: NavItem[] = NAV_GROUPS.flatMap((g) => g.items)
