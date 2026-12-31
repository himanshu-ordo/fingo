import { render, screen, within } from '@testing-library/react'
import { MemoryRouter } from 'react-router'
import { beforeEach, expect, test, vi } from 'vitest'
import * as system from '../features/system/api'
import { ApiError } from '../lib/api'
import { SystemStatusPage } from './SystemStatusPage'

vi.mock('../features/system/api')

const row = (name: string) => within(screen.getByText(name).closest('li')!)

beforeEach(() => {
  vi.mocked(system.getSystemStatus).mockResolvedValue({
    status: 'ok',
    components: { database: 'ok', redis: 'ok', execution: 'ok' },
  })
  vi.mocked(system.runHeartbeat).mockResolvedValue({
    id: '1',
    status: 'succeeded',
    result: { worker: 'celery@mac', completed_at: '2026-01-01T00:00:00Z' },
  })
})

const show = () =>
  render(
    <MemoryRouter>
      <SystemStatusPage />
    </MemoryRouter>,
  )

test('shows every service working', async () => {
  show()
  expect(await screen.findAllByText('Working')).toHaveLength(5)
  expect(row('Worker').getByText('Job finished by celery@mac')).toBeVisible()
})

test('shows which service is down', async () => {
  vi.mocked(system.getSystemStatus).mockResolvedValue({
    status: 'degraded',
    components: { database: 'ok', redis: 'ok', execution: 'error' },
  })
  show()
  expect(await screen.findByText('Not responding')).toBeVisible()
  expect(row('Execution service').getByText('Not responding')).toBeVisible()
  expect(row('Database').getByText('Working')).toBeVisible()
})

test('shows a worker that never answers', async () => {
  vi.mocked(system.runHeartbeat).mockRejectedValue(new ApiError('timeout', 'No worker picked it up.'))
  show()
  expect(await screen.findByText('No worker picked it up.')).toBeVisible()
  expect(row('Worker').getByText('Not responding')).toBeVisible()
})

test('does not guess about other services when the API is unreachable', async () => {
  const down = new ApiError('network_error', 'FINGO could not be reached.')
  vi.mocked(system.getSystemStatus).mockRejectedValue(down)
  vi.mocked(system.runHeartbeat).mockRejectedValue(down)
  show()
  expect(await screen.findByRole('alert')).toHaveTextContent('FINGO could not be reached.')
  expect(row('API').getByText('Not responding')).toBeVisible()
  expect(screen.getAllByText('Unknown')).toHaveLength(4)
})
