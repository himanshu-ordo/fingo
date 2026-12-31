import { request } from '../../lib/api'

export interface Preview {
  /** Ends with a slash. Whoever knows it can see the website, for up to two hours. */
  url: string
  revision: number
}

export const openPreview = (projectId: string) =>
  request<Preview>({ method: 'POST', url: `/projects/${projectId}/preview`, timeout: 30_000 })

export interface PageProblem {
  page: string
  message: string
  file: string
  line: number
}

export type News =
  | { type: 'loaded' | 'missing' | 'expired'; page: string }
  | ({ type: 'error' } & PageProblem)

/** Reads a message from inside the preview. Generated code can send anything, so nothing in it is
    trusted: it is only ever shown as text, or compared. */
export function readNews(data: unknown): News | null {
  if (typeof data !== 'object' || data === null) return null
  const { fingo, type, page, message, file, line } = data as Record<string, unknown>
  if (fingo !== 'preview' || typeof page !== 'string' || page.length > 200) return null
  if (type === 'loaded' || type === 'missing' || type === 'expired') return { type, page }
  if (type !== 'error' || typeof message !== 'string') return null
  return {
    type,
    page,
    message: message.slice(0, 300),
    file: typeof file === 'string' ? file.slice(0, 200) : '',
    line: typeof line === 'number' ? line : 0,
  }
}
