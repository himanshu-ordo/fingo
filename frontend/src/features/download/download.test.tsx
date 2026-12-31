import { act, fireEvent, render, screen } from '@testing-library/react'
import { beforeEach, expect, test, vi } from 'vitest'
import { ApiError } from '../../lib/api'
import * as api from './api'
import { DownloadPanel } from './DownloadPanel'

vi.mock('./api')

const result = { export_id: '7', name: 'bakery.zip', files: 3, size: 2048, needs_server: false }
const press = () => act(async () => fireEvent.click(screen.getByRole('button', { name: 'Download ZIP' })))

beforeEach(() => {
  vi.resetAllMocks()
  vi.mocked(api.startExport).mockResolvedValue({ id: '1', status: 'succeeded', result, error: null })
  vi.mocked(api.getLink).mockResolvedValue({ url: 'https://s.test/x' })
})

test('one press packs the website and saves it', async () => {
  render(<DownloadPanel projectId="1" unsaved={false} />)
  await press()
  expect(api.getLink).toHaveBeenCalledWith('1', '7')
  expect(api.follow).toHaveBeenCalledWith('https://s.test/x')
  expect(screen.getByRole('status')).toHaveTextContent('bakery.zip is in your downloads: 3 files, 2 KB.')
  expect(screen.queryByText(/need a web host/)).toBeNull()
})

test('it says what is not in it, and what does not work from a folder', async () => {
  vi.mocked(api.startExport).mockResolvedValue({
    id: '1', status: 'succeeded', result: { ...result, needs_server: true }, error: null,
  })
  render(<DownloadPanel projectId="1" unsaved />)
  expect(screen.getByText(/not saved are not in it/)).toBeVisible()
  await press()
  expect(screen.getByText(/need a web host/)).toBeVisible()
})

test('a download that fails says why and saves nothing', async () => {
  vi.mocked(api.startExport).mockRejectedValue(new ApiError('too_large', 'A download can have 50 MB at most.', 409))
  render(<DownloadPanel projectId="1" unsaved={false} />)
  await press()
  expect(screen.getByRole('alert')).toHaveTextContent('A download can have 50 MB at most.')
  expect(api.follow).not.toHaveBeenCalled()
  expect(screen.getByRole('button', { name: 'Download ZIP' })).toBeEnabled()
})
