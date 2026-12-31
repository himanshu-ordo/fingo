import { AxiosError, type AxiosResponse } from 'axios'
import { expect, test } from 'vitest'
import { toApiError } from './api'

const failure = (status: number, data: unknown) =>
  new AxiosError('failed', undefined, undefined, undefined, { status, data } as AxiosResponse)

test('reads the API error format', () => {
  const error = toApiError(
    failure(503, { error: { code: 'service_unavailable', message: 'Try again.', details: null } }),
  )
  expect(error).toMatchObject({ code: 'service_unavailable', message: 'Try again.', status: 503 })
})

test.each([
  ['a proxy error page', failure(502, '<html></html>'), 'bad_response'],
  ['an empty body', failure(500, null), 'bad_response'],
  ['no response', new AxiosError('Network Error'), 'network_error'],
  ['anything else', new Error('boom'), 'unknown'],
])('handles %s', (_name, input, code) => {
  expect(toApiError(input).code).toBe(code)
})
