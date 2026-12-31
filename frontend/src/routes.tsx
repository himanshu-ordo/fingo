import type { RouteObject } from 'react-router'
import { GuestOnly, RequireUser, SessionGate } from './features/auth/guards'
import { OceanLayout } from './features/ocean/OceanLayout'
import { AuthPage } from './pages/AuthPage'
import { HomePage } from './pages/HomePage'
import { NotFoundPage } from './pages/NotFoundPage'
import { ProjectPage } from './pages/ProjectPage'
import { ProjectsPage } from './pages/ProjectsPage'
import { SystemStatusPage } from './pages/SystemStatusPage'

export const routes: RouteObject[] = [
  // The landing page draws the same sea itself, with the waterline and the wordmark.
  { path: '/', element: <HomePage /> },
  {
    element: <OceanLayout />,
    children: [
      {
        element: <SessionGate />,
        children: [
          {
            element: <GuestOnly />,
            children: [
              // Keys, so that one form's text and errors do not carry over to the other.
              { path: '/login', element: <AuthPage key="login" mode="login" /> },
              { path: '/register', element: <AuthPage key="register" mode="register" /> },
            ],
          },
          {
            element: <RequireUser />,
            children: [
              { path: '/projects', element: <ProjectsPage /> },
              { path: '/projects/:id', element: <ProjectPage /> },
            ],
          },
        ],
      },
      // The endpoints behind this page are switched off in production.
      ...(import.meta.env.DEV ? [{ path: '/status', element: <SystemStatusPage /> }] : []),
      { path: '*', element: <NotFoundPage /> },
    ],
  },
]
