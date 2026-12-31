import { act, fireEvent, render, screen } from '@testing-library/react'
import { beforeEach, expect, test, vi } from 'vitest'
import { ApiError, request } from '../../lib/api'
import type { Job } from '../jobs/api'
import type { Builder, Built } from './api'
import { BuildPanel } from './BuildPanel'
import { useBuild } from './useBuild'

vi.mock('../../lib/api', async (original) => ({ ...(await original<object>()), request: vi.fn() }))

const job = (extra: Partial<Job<Built>> = {}, instruction = '') => ({
  id: 'j', status: 'running' as const, result: null, error: null, instruction, ...extra,
})
const writing = job({
  progress: { stage: 'writing', line: 'Writing index.html', seconds: { understanding: 8, planning: 1.5 } },
})
const done = job({
  status: 'succeeded',
  result: { summary: 'A bakery site.', files: ['index.html'], problems: [], seconds: { writing: 60, checking: 5 } },
})
const builder = (extra: Partial<Builder> = {}): Builder => ({ enabled: true, sent_to: null, recent: [], ...extra })

const reply = (...replies: (object | ApiError)[]) => {
  for (const one of replies) {
    if (one instanceof ApiError) vi.mocked(request).mockRejectedValueOnce(one)
    else vi.mocked(request).mockResolvedValueOnce(one)
  }
}

const onUndone = vi.fn()
function Panel({ empty, unsaved }: { empty: boolean; unsaved: boolean }) {
  return <BuildPanel projectId="p" build={useBuild('p')} {...{ empty, unsaved, onUndone }} />
}
const show = async (empty = true, unsaved = false) => {
  const view = render(<Panel empty={empty} unsaved={unsaved} />)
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
  expect(screen.getByRole('status')).toHaveTextContent('A bakery site.')
  expect(screen.getByText('Written: index.html.')).toBeVisible()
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
  expect(screen.getByRole('alert')).toHaveTextContent('used all your AI requests for today')
  await click('Try again')
  const keys = vi.mocked(request).mock.calls.slice(1).map(([config]) => config.headers?.['Idempotency-Key'] as string)
  expect(keys[0]).toBe(keys[1])
  expect(keys[1]).not.toBe(keys[2])
})

test('offers nothing when building is switched off', async () => {
  reply(builder({ enabled: false }))
  const { container } = await show()
  expect(container).toBeEmptyDOMElement()
})

const type = (text: string) => fireEvent.change(screen.getByLabelText('What should FINGO change?'), { target: { value: text } })

test('changes a website and can undo that', async () => {
  const changed = job({
    status: 'succeeded',
    result: { summary: 'Now green.', files: ['a.css'], deleted: ['b.html'], undo: 'v1', problems: [], seconds: { writing: 9 } },
  })
  reply(builder({ sent_to: 'Google Gemini' }), job(), changed, {})
  await show(false)
  expect(screen.getByText(/the text of your files are sent to Google Gemini/)).toBeVisible()
  expect(screen.getByRole('button', { name: 'Change my website' })).toBeDisabled()
  type('  Make it green ')
  await click('Change my website')
  expect(vi.mocked(request).mock.calls[1][0].data).toEqual({ instruction: 'Make it green' })
  expect(screen.getByText('“Make it green”')).toBeVisible()
  await pass(1000)
  expect(screen.getByText('Changed: a.css. Deleted: b.html.')).toBeVisible()
  expect(screen.getByLabelText('What should FINGO change?')).toHaveValue('')
  await click('Undo this change')
  expect(vi.mocked(request).mock.lastCall![0].url).toBe('/projects/p/snapshots/v1/restore')
  expect(onUndone).toHaveBeenCalledOnce()
  expect(screen.queryByText('Now green.')).toBeNull()
})

test('a request that failed does not have to be typed again', async () => {
  const failed = job({ status: 'failed', error: { code: 'x', message: 'No.' } }, 'Add a map')
  reply(builder({ recent: [failed] }), new ApiError('network_error', 'Offline.'), new ApiError('network_error', 'Offline.'))
  await show(false)
  expect(screen.getByRole('alert')).toHaveTextContent('No.')
  expect(screen.getByLabelText('What should FINGO change?')).toHaveValue('Add a map')
  await click('Change my website')
  expect(screen.getByRole('alert')).toHaveTextContent('Offline.')
  type('Add a menu')
  await click('Change my website')
  // Another request needs another key, or the API would think it is the same one.
  const keys = vi.mocked(request).mock.calls.slice(1).map(([config]) => config.headers?.['Idempotency-Key'] as string)
  expect(keys[0]).not.toBe(keys[1])
})

test('unsaved text has to be saved first', async () => {
  reply(builder())
  await show(false, true)
  type('Make it green')
  expect(screen.getByRole('button', { name: 'Change my website' })).toBeDisabled()
  expect(screen.getByText(/Save your open changes first/)).toBeVisible()
})
