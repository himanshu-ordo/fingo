import { request } from '../../lib/api'
import type { Job } from '../jobs/api'

export interface Built {
  summary: string
  files: string[]
  deleted?: string[]
  /** The version to go back to, if this was a change. */
  undo?: string
  problems: { path: string | null; line: number | null; message: string }[]
  seconds: Record<string, number>
}

export interface Builder {
  enabled: boolean
  /** The company that receives the description, if any. */
  sent_to: string | null
  /** `instruction` is empty if it built a new website. */
  recent: (Job<Built> & { instruction: string })[]
}

const at = (projectId: string) => `/projects/${projectId}/generations`

export const getBuilder = (projectId: string) => request<Builder>({ url: at(projectId) })

export const startBuild = (projectId: string, key: string, instruction: string) =>
  request<Job<Built>>({
    method: 'POST',
    url: at(projectId),
    headers: { 'Idempotency-Key': key },
    data: instruction ? { instruction } : {},
  })
