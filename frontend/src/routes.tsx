import type { RouteObject } from 'react-router'
import { HomePage } from './pages/HomePage'
import { NotFoundPage } from './pages/NotFoundPage'
import { SystemStatusPage } from './pages/SystemStatusPage'

export const routes: RouteObject[] = [
  { path: '/', element: <HomePage /> },
  // The endpoints behind this page are switched off in production.
  ...(import.meta.env.DEV ? [{ path: '/status', element: <SystemStatusPage /> }] : []),
  { path: '*', element: <NotFoundPage /> },
]
