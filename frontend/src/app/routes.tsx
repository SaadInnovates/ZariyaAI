import type { RouteObject } from 'react-router'
import { Dashboard } from '../pages/Dashboard'
import { Landing } from '../pages/Landing'
import { NotFound } from '../pages/NotFound'
import { Loading } from '../components/ui'
import { Layout, MarketingLayout } from './Layout'

// Landing and Dashboard load at once (the phone-first screens, no charts). The chart pages are split out so the
// charting library is only downloaded when one of them is opened; the landing page's 3D scene is split out too.
const lazy = <M,>(load: () => Promise<M>, name: keyof M) => async () => ({ Component: (await load())[name] as React.ComponentType })

export const routes: RouteObject[] = [
  {
    element: <MarketingLayout />,
    children: [{ path: '/', element: <Landing /> }],
  },
  {
    element: <Layout />,
    // shown while a lazily loaded page is downloaded on the very first navigation
    hydrateFallbackElement: <div className="mx-auto max-w-6xl p-6"><Loading label="Loading page" /></div>,
    children: [
      { path: '/dashboard', element: <Dashboard /> },
      { path: '/explorer', lazy: lazy(() => import('../pages/Explorer'), 'Explorer') },
      { path: '/movers', lazy: lazy(() => import('../pages/Movers'), 'Movers') },
      { path: '/analytics', lazy: lazy(() => import('../pages/Analytics'), 'Analytics') },
      { path: '/report', lazy: lazy(() => import('../pages/Report'), 'Report') },
      { path: '/compare', lazy: lazy(() => import('../pages/Compare'), 'Compare') },
      { path: '/forecasting', lazy: lazy(() => import('../pages/Forecasting'), 'Forecasting') },
      { path: '/assistant', lazy: lazy(() => import('../pages/Assistant'), 'Assistant') },
      { path: '/data-health', lazy: lazy(() => import('../pages/DataHealth'), 'DataHealth') },
      { path: '/admin-overview', lazy: lazy(() => import('../pages/AdminOverview'), 'AdminOverview') },
      { path: '*', element: <NotFound /> },
    ],
  },
]
