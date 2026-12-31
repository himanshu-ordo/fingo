import { request } from '../../lib/api'
import type { Job } from '../jobs/api'

export interface Built {
  summary: string
  files: string[]
  problems: { path: string | null; line: number | null; message: string }[]
  seconds: Record<string, number>
}

export interface Builder {
  enabled: boolean
  /** The company that receives the description, if any. */
  sent_to: string | null
  recent: Job<Built>[]
}

const at = (projectId: string) => `/projects/${projectId}/generations`

export const getBuilder = (projectId: string) => request<Builder>({ url: at(projectId) })

export const startBuild = (projectId: string, key: string) =>
  request<Job<Built>>({ method: 'POST', url: at(projectId), headers: { 'Idempotency-Key': key } })
