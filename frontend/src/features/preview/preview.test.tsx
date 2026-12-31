import { act, fireEvent, render, screen } from '@testing-library/react'
import { beforeEach, expect, test, vi } from 'vitest'
import { ApiError } from '../../lib/api'
import type { ProjectFile } from '../files/api'
import * as api from './api'
import { PreviewPanel } from './PreviewPanel'

vi.mock('./api', async (original) => ({ ...(await original<object>()), openPreview: vi.fn() }))
const open = vi.mocked(api.openPreview)

const file = (path: string, version = 1): ProjectFile => ({
  id: path, path, version, kind: 'text', content_type: 'text/html', size: 1, updated_at: '',
})
const START = file('index.html')
const frame = () => screen.getByTitle<HTMLIFrameElement>('Preview of your website')
const pass = (ms: number) => act(() => vi.advanceTimersByTimeAsync(ms))
const say = (data: object, source: MessageEventSource | null = frame().contentWindow) =>
  act(() => dispatchEvent(new MessageEvent('message', { data: { fingo: 'preview', ...data }, source })))
const show = async (files: ProjectFile[]) => {
  const view = render(<PreviewPanel projectId="p" files={files} />)
  await pass(0)
  return { change: async (next: ProjectFile[]) => {
    view.rerender(<PreviewPanel projectId="p" files={next} />)
    await pass(0)
  } }
}

beforeEach(() => {
  vi.useFakeTimers()
  open.mockReset().mockResolvedValue({ url: 'http://preview.test/p/t/', revision: 1 })
})

test('reloads only when files changed, and stays on the page that is open', async () => {
  const { change } = await show([START])
  expect(frame().getAttribute('src')).toBe('http://preview.test/p/t/index.html?v=1')
  expect(screen.getByRole('status')).toHaveTextContent('Loading the preview…')
  say({ type: 'loaded', page: 'index.html' })
  expect(screen.getByRole('status')).toBeEmptyDOMElement()
  say({ type: 'loaded', page: 'about us.html' })
  expect(frame().getAttribute('src')).toContain('index.html?v=1') // Following a link is no reload.

  await change([{ ...START }])
  expect(open).toHaveBeenCalledTimes(1)
  await change([{ ...START, version: 2 }])
  expect(frame().getAttribute('src')).toBe('http://preview.test/p/t/about%20us.html?v=2')
  say({ type: 'missing', page: 'about us.html' })
  await pass(0)
  expect(frame().getAttribute('src')).toBe('http://preview.test/p/t/index.html?v=3')
})

test('an older answer never replaces a newer one', async () => {
  let answer: (preview: api.Preview) => void = () => {}
  open.mockReturnValueOnce(new Promise((resolve) => (answer = resolve)))
  const { change } = await show([START])
  await change([{ ...START, version: 2 }])
  await change([{ ...START, version: 3 }])
  expect(open).toHaveBeenCalledTimes(1)
  answer({ url: 'http://preview.test/p/t/', revision: 1 })
  await pass(0)
  expect(open).toHaveBeenCalledTimes(2)
})

test('says when it does not load, and tries again', async () => {
  open.mockRejectedValueOnce(new ApiError('service_unavailable', 'Not now.', 503))
  await show([START])
  expect(screen.getByRole('alert')).toHaveTextContent('Not now.')
  fireEvent.click(screen.getByRole('button', { name: 'Try again' }))
  await pass(0)
  expect(screen.queryByRole('alert')).toBeNull()
  fireEvent.load(frame()) // What a browser does for its own error page, too.
  await pass(4_000)
  expect(screen.getByRole('alert')).toHaveTextContent('The preview did not load.')
})

test('a preview that is over is opened again, but not forever', async () => {
  await show([START])
  say({ type: 'expired', page: 'index.html' })
  await pass(0)
  expect(open).toHaveBeenCalledTimes(2)
  say({ type: 'expired', page: 'index.html' })
  await pass(0)
  expect(open).toHaveBeenCalledTimes(2)
})

test('shows problems of the page as text, and ignores everyone else', async () => {
  await show([START])
  const error = { type: 'error', page: 'index.html', message: '<b>x</b> is not defined', file: 'js/a.js', line: 4 }
  say(error, window)
  say({ ...error, fingo: 'other' })
  say({ ...error, message: { evil: true } })
  expect(screen.queryByText(/reported/)).toBeNull()
  for (let i = 0; i < 30; i++) say(error)
  expect(screen.getByText('The website reported 20 problems:')).toBeVisible()
  expect(screen.getAllByText('<b>x</b> is not defined')).toHaveLength(20)
  expect(screen.getAllByText('js/a.js, line 4:')).toHaveLength(20)
})

test('the frame never gets an identity', async () => {
  await show([START])
  expect(frame().getAttribute('sandbox')).not.toMatch(/allow-same-origin|allow-top-navigation/)
})

test('without a start page there is nothing to show', async () => {
  await show([file('about.html')])
  expect(screen.getByText(/Add a file called index.html/)).toBeVisible()
  expect(open).not.toHaveBeenCalled()
})
