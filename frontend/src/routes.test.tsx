import { render, screen } from '@testing-library/react'
import { createMemoryRouter, RouterProvider } from 'react-router'
import { beforeEach, expect, test, vi } from 'vitest'
import { useSession } from './features/auth/session'
import * as projects from './features/projects/api'
import { routes } from './routes'

vi.mock('./features/projects/api')
vi.mock('./features/build/api', () => ({
  getBuilder: () => Promise.resolve({ enabled: true, sent_to: null, recent: [] }),
}))
vi.mock('./features/testing/api', () => ({
  getTesting: () => Promise.resolve({ enabled: true, latest: null, report: null }),
}))
vi.mock('./features/preview/api', () => ({ openPreview: () => new Promise(() => {}) }))
vi.mock('./features/versions/api', () => ({ listVersions: () => Promise.resolve([]) }))
vi.mock('./features/files/api', () => ({ listFiles: () => Promise.resolve([]) }))

const visit = (path: string, status: 'signed-in' | 'signed-out' | 'unavailable') => {
  const user = status === 'signed-in' ? { id: '1', email: 'ada@example.com' } : null
  useSession.setState({ status, user, load: () => Promise.resolve() })
  const router = createMemoryRouter(routes, { initialEntries: [path] })
  render(<RouterProvider router={router} />)
  return router
}

beforeEach(() => {
  vi.mocked(projects.listProjects).mockResolvedValue({ data: [], meta: { count: 0, page: 1, pages: 1 } })
})

test('signed-out visitors are sent to log in, then back to where they were going', async () => {
  const router = visit('/projects/42', 'signed-out')
  expect(await screen.findByRole('heading', { name: 'Log in' })).toBeVisible()
  vi.mocked(projects.getProject).mockResolvedValue({
    id: '42', name: 'Bakery', goal: 'A site', created_at: '2026-01-01T00:00:00Z', updated_at: '2026-01-01T00:00:00Z',
  })
  useSession.setState({ status: 'signed-in', user: { id: '1', email: 'ada@example.com' } })
  expect(await screen.findByRole('heading', { name: 'Bakery' })).toBeVisible()
  expect(router.state.location.pathname).toBe('/projects/42')
})

test('signed-in users skip the log in page', async () => {
  const router = visit('/login', 'signed-in')
  expect(await screen.findByText(/No projects yet/)).toBeVisible()
  expect(router.state.location.pathname).toBe('/projects')
})

test('the home page leads somewhere', async () => {
  visit('/', 'signed-out')
  for (const link of await screen.findAllByRole('link', { name: 'Get started' })) {
    expect(link).toHaveAttribute('href', '/register')
  }
  expect(screen.getByRole('link', { name: 'Log in' })).toHaveAttribute('href', '/login')
})

test('an unreachable API offers a retry', async () => {
  visit('/projects', 'unavailable')
  expect(await screen.findByRole('button', { name: 'Try again' })).toBeVisible()
})
