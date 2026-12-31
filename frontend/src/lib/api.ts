import axios, { type AxiosRequestConfig } from 'axios'

/** Every failed request ends up as one of these, whatever went wrong. */
export class ApiError extends Error {
  readonly code: string
  readonly status: number | null
  readonly details: unknown

  constructor(code: string, message: string, status: number | null = null, details: unknown = null) {
    super(message)
    this.name = 'ApiError'
    this.code = code
    this.status = status
    this.details = details
  }
}

const http = axios.create({
  baseURL: import.meta.env.VITE_API_BASE_URL ?? '/api/v1',
  timeout: 10_000,
})

export function toApiError(error: unknown): ApiError {
  if (!axios.isAxiosError(error)) return new ApiError('unknown', 'Something went wrong.')
  if (!error.response) return new ApiError('network_error', 'FINGO could not be reached.')

  const { status, data } = error.response
  const body = (data as { error?: { code: string; message: string; details: unknown } } | null)?.error
  return body
    ? new ApiError(body.code, body.message, status, body.details)
    : new ApiError('bad_response', 'FINGO could not be reached.', status)
}

/** Sends a request and unwraps the API's `{ data }` envelope. */
export async function request<T>(config: AxiosRequestConfig): Promise<T> {
  try {
    const response = await http.request<{ data: T }>(config)
    return response.data.data
  } catch (error) {
    throw toApiError(error)
  }
}
