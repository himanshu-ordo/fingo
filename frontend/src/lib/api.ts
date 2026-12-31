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
  // Django's names for its CSRF cookie and header.
  xsrfCookieName: 'csrftoken',
  xsrfHeaderName: 'X-CSRFToken',
})

let onSignedOut = () => {}

/** Registers what to do when the API says the session has ended. */
export function setSignedOutHandler(handler: () => void) {
  onSignedOut = handler
}

export function toApiError(error: unknown): ApiError {
  if (!axios.isAxiosError(error)) return new ApiError('unknown', 'Something went wrong.')
  if (!error.response) return new ApiError('network_error', 'FINGO could not be reached.')

  const { status, data } = error.response
  const body = (data as { error?: { code: string; message: string; details: unknown } } | null)?.error
  return body
    ? new ApiError(body.code, body.message, status, body.details)
    : new ApiError('bad_response', 'FINGO could not be reached.', status)
}

async function send<T>(config: AxiosRequestConfig): Promise<T> {
  try {
    return (await http.request<T>(config)).data
  } catch (cause) {
    const error = toApiError(cause)
    if (error.status === 401) onSignedOut()
    throw error
  }
}

/** Sends a request and unwraps the API's `{ data }` envelope. */
export async function request<T>(config: AxiosRequestConfig): Promise<T> {
  // A 204 reply has no body at all.
  return (await send<{ data: T } | undefined>(config))?.data as T
}

export interface Page<T> {
  data: T[]
  meta: { count: number; page: number; pages: number }
}

export const requestPage = <T>(config: AxiosRequestConfig) => send<Page<T>>(config)

/** Splits an error into messages for each field and one for the form as a whole. */
export function toFormErrors(cause: unknown): { form: string | null; fields: Record<string, string[]> } {
  const error = cause instanceof ApiError ? cause : toApiError(cause)
  if (error.code === 'validation_error' && error.details && typeof error.details === 'object') {
    return { form: null, fields: error.details as Record<string, string[]> }
  }
  const form =
    error.code === 'throttled' ? 'Too many attempts. Wait a few minutes, then try again.' : error.message
  return { form, fields: {} }
}
