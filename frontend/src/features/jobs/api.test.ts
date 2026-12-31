import { beforeEach, expect, test, vi } from 'vitest'
import { ApiError, request } from '../../lib/api'
import { waitForJob, type Job } from './api'

vi.mock('../../lib/api', async (original) => ({ ...(await original<object>()), request: vi.fn() }))

const job = (status: Job<number>['status'], extra: Partial<Job<number>> = {}): Job<number> => ({
  id: '1', status, result: null, error: null, ...extra,
})
const { signal } = new AbortController()

beforeEach(() => {
  vi.useFakeTimers()
  vi.mocked(request).mockReset()
})

test('waits until the job is done, through a lost connection', async () => {
  vi.mocked(request)
    .mockResolvedValueOnce(job('running'))
    .mockRejectedValueOnce(new ApiError('network_error', ''))
    .mockRejectedValueOnce(new ApiError('service_unavailable', '', 503))
    .mockResolvedValueOnce(job('succeeded', { result: 7 }))
  const result = waitForJob(job('queued'), signal)
  await vi.runAllTimersAsync()
  await expect(result).resolves.toBe(7)
})

test('a failed job rejects with its own message', async () => {
  const failed = job('failed', { error: { code: 'x', message: 'Too big.' } })
  await expect(waitForJob(failed, signal)).rejects.toThrow('Too big.')
})

test('a job that cannot be seen any more stops the waiting', async () => {
  vi.mocked(request).mockRejectedValue(new ApiError('not_found', 'Not found.', 404))
  const result = expect(waitForJob(job('queued'), signal)).rejects.toThrow('Not found.')
  await vi.runAllTimersAsync()
  await result
  expect(request).toHaveBeenCalledTimes(1)
})
