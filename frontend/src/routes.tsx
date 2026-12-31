import type { RouteObject } from 'react-router'
import { HomePage } from './pages/HomePage'
import { NotFoundPage } from './pages/NotFoundPage'
import { SystemStatusPage } from './pages/SystemStatusPage'

export const routes: RouteObject[] = [
  { path: '/', element: <HomePage /> },
  { path: '/status', element: <SystemStatusPage /> },
  { path: '*', element: <NotFoundPage /> },
]
