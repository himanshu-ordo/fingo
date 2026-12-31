import { act, fireEvent, render, screen } from '@testing-library/react'
import { beforeEach, expect, test, vi } from 'vitest'
import type { ProjectFile } from '../files/api'
import * as jobs from '../jobs/api'
import { ApiError } from '../../lib/api'
import * as api from './api'
import { fixRequest } from './fix-request'
import { TestPanel } from './TestPanel'

vi.mock('./api')
vi.mock('../jobs/api')

const file = (version = 1) => ({ id: 'index.html', path: 'index.html', kind: 'text', version }) as ProjectFile
const finding = (message: string, more: Partial<api.Finding> = {}): api.Finding => ({
  level: 'problem', message, page: 'index.html', path: null, line: null, ...more,
})
const report = (problems: api.Finding[] = [], more: Partial<api.Report> = {}): api.Report => ({
  passed: problems.length === 0,
  outdated: false,
  created_at: '2026-01-01T00:00:00Z',
  checks: [
    { name: 'files', done: true, problems: [] },
    { name: 'scripts', done: true, problems },
  ],
  pages: [{ page: 'index.html', title: 'Hi', pictures: { phone: 'https://s.test/1.jpg' } }],
  tried: 1,
  skipped: [],
  ...more,
})
const job = (status: api.TestJob['status']): api.TestJob => ({ id: '1', status, result: null, error: null })
const answer = (more: Partial<api.Testing>) =>
  vi.mocked(api.getTesting).mockResolvedValue({ enabled: true, latest: null, report: null, ...more })

const panel = (version: number, onFix?: (one: api.Report) => void) => (
  <TestPanel projectId="1" files={[file(version)]} unsaved={false} onFix={onFix} />
)
const show = async (onFix?: (one: api.Report) => void) => {
  const view = render(panel(1, onFix))
  await act(async () => {})
  return view
}

beforeEach(() => vi.resetAllMocks())

test('a test that already runs is found again', async () => {
  answer({ latest: job('running') })
  let finish = () => {}
  vi.mocked(jobs.waitForJob).mockReturnValue(new Promise((resolve) => (finish = () => resolve(undefined))))
  await show()
  expect(screen.getByRole('button', { name: 'Testing…' })).toBeDisabled()
  answer({ latest: job('succeeded'), report: report() })
  await act(async () => finish())
  expect(screen.getByRole('heading', { name: 'Your website works' })).toBeVisible()
  expect(screen.getByRole('img', { name: 'index.html on a phone' })).toBeVisible()
})

test('problems can be handed to FINGO, but not those of older files', async () => {
  const found = report([finding('x is not defined', { path: 'app.js', line: 3 }), finding('Maybe', { level: 'hint' })])
  answer({ report: found })
  const onFix = vi.fn()
  const { rerender } = await show(onFix)
  expect(screen.getByRole('heading', { name: '1 problem found' })).toBeVisible()
  fireEvent.click(screen.getByRole('button', { name: 'Let FINGO fix this' }))
  expect(onFix).toHaveBeenCalledWith(found)
  rerender(panel(2, onFix))
  expect(screen.getByText(/You have changed the website since this test/)).toBeVisible()
  expect(screen.queryByRole('button', { name: 'Let FINGO fix this' })).toBeNull()
})

test('a test that cannot start says so, and tries again under the same key', async () => {
  answer({})
  vi.mocked(api.startTest).mockRejectedValue(new ApiError('network_error', 'FINGO could not be reached.'))
  await show()
  for (let i = 0; i < 2; i += 1) {
    await act(async () => fireEvent.click(screen.getByRole('button', { name: 'Test my website' })))
    expect(screen.getByRole('alert')).toHaveTextContent('FINGO could not be reached.')
  }
  const [[, first], [, second]] = vi.mocked(api.startTest).mock.calls
  expect(first).toBe(second)
})

test('without a test browser there is no panel', async () => {
  answer({ enabled: false })
  await show()
  expect(screen.queryByRole('region')).toBeNull()
})

test('the request to the AI names every problem that fits', () => {
  const request = fixRequest(
    report([finding('x is not defined', { path: 'app.js', line: 3 }), finding('It is empty.'), finding('Maybe', { level: 'hint' })]),
  )
  expect(request).toBe(
    'Fix these problems, which a test in a browser found:\n- app.js, line 3: x is not defined\n- index.html: It is empty.',
  )
  const long = fixRequest(report(Array.from({ length: 50 }, () => finding('y'.repeat(300)))))
  expect(long.length).toBeLessThanOrEqual(2000)
})
