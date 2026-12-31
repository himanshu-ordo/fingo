import { request } from '../../lib/api'
import type { Job } from '../jobs/api'

export interface Export {
  export_id: string
  name: string
  files: number
  size: number
  /** Some pages do not work when they are opened from a folder. */
  needs_server: boolean
}

const at = (projectId: string) => `/projects/${projectId}/exports`

/** The job is done already if nothing changed since the last download. */
export const startExport = (projectId: string, key: string) =>
  request<Job<Export>>({ method: 'POST', url: at(projectId), headers: { 'Idempotency-Key': key } })

export const getLink = (projectId: string, exportId: string) =>
  request<{ url: string }>({ url: `${at(projectId)}/${exportId}/link` })

/** The answer is a file to save, so the page stays where it is. */
export const follow = (url: string) => location.assign(url)
