import { act, fireEvent, render, screen } from '@testing-library/react'
import { beforeEach, expect, test, vi } from 'vitest'
import { ApiError, request } from '../../lib/api'
import type { Job } from '../jobs/api'
import type { Builder, Built } from './api'
import { BuildPanel } from './BuildPanel'
import { useBuild } from './useBuild'

vi.mock('../../lib/api', async (original) => ({ ...(await original<object>()), request: vi.fn() }))

const job = (extra: Partial<Job<Built>> = {}): Job<Built> => ({
  id: 'j', status: 'running', result: null, error: null, ...extra,
})
const writing = job({
  progress: { stage: 'writing', line: 'Writing index.html', seconds: { understanding: 8, planning: 1.5 } },
})
const done = job({
  status: 'succeeded',
  result: { summary: 'A bakery site.', files: ['index.html'], problems: [], seconds: { writing: 60, checking: 5 } },
})
const builder = (extra: Partial<Builder> = {}): Builder => ({ enabled: true, sent_to: null, recent: [], ...extra })

const reply = (...replies: (Builder | Job<Built> | ApiError)[]) => {
  for (const one of replies) {
    if (one instanceof ApiError) vi.mocked(request).mockRejectedValueOnce(one)
    else vi.mocked(request).mockResolvedValueOnce(one)
  }
}

function Panel({ empty }: { empty: boolean }) {
  return <BuildPanel build={useBuild('p')} empty={empty} />
}
const show = async (empty = true) => {
  const view = render(<Panel empty={empty} />)
  await act(() => vi.advanceTimersByTimeAsync(0))
  return view
}
const pass = (ms: number) => act(() => vi.advanceTimersByTimeAsync(ms))
const click = async (name: string) => {
  fireEvent.click(screen.getByRole('button', { name }))
  await pass(0)
}

beforeEach(() => {
  vi.useFakeTimers()
  vi.mocked(request).mockReset()
})

test('builds a website and shows each step', async () => {
  reply(builder({ sent_to: 'Google Gemini' }), job({ status: 'queued' }), writing, done)
  await show()
  expect(screen.getByText(/is sent to Google Gemini/)).toBeVisible()
  await click('Build my website')
  expect(screen.getByText('Waiting to start')).toBeVisible()
  await pass(500)
  expect(screen.getByText('Writing index.html')).toBeVisible()
  expect(screen.getByRole('listitem', { current: 'step' })).toHaveTextContent('Writing files')
  expect(screen.getByText('8.0s')).toBeVisible()
  await pass(1000)
  expect(screen.getByRole('heading', { name: 'Done in 1m 5s' })).toBeVisible()
  expect(screen.getByRole('status')).toHaveTextContent('A bakery site. You can find its 1 file below.')
})

test('finds a running build after a reload', async () => {
  reply(builder({ recent: [writing] }))
  const { unmount } = await show()
  expect(screen.getByText('Writing index.html')).toBeVisible()
  unmount()
  await pass(10_000)
  expect(request).toHaveBeenCalledTimes(1) // It stops asking once nobody is looking.
})

test('a failed build says why and can be tried again', async () => {
  const failed = job({ status: 'failed', error: { code: 'ai_quota', message: 'Try again tomorrow.' } })
  reply(builder({ recent: [failed] }), job(), done)
  await show()
  expect(screen.getByRole('alert')).toHaveTextContent('Try again tomorrow.')
  await click('Try again')
  expect(screen.queryByRole('alert')).toBeNull()
})

test('a lost reply reuses its key, an answered one does not', async () => {
  reply(builder(), new ApiError('network_error', 'FINGO could not be reached.'), new ApiError('throttled', '', 429), job())
  await show()
  await click('Build my website')
  await click('Try again')
  expect(screen.getByRole('alert')).toHaveTextContent('used all your builds for today')
  await click('Try again')
  const keys = vi.mocked(request).mock.calls.slice(1).map(([config]) => config.headers?.['Idempotency-Key'] as string)
  expect(keys[0]).toBe(keys[1])
  expect(keys[1]).not.toBe(keys[2])
})

test.each([
  ['the project already has a website', builder(), false],
  ['building is switched off', builder({ enabled: false }), true],
])('offers nothing when %s', async (_, found, empty) => {
  reply(found)
  const { container } = await show(empty)
  expect(container).toBeEmptyDOMElement()
})
