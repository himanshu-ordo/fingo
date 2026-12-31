import { request } from '../../lib/api'
import type { Job } from '../jobs/api'

export type Size = 'computer' | 'phone'

export interface Finding {
  /** A hint is worth knowing, but may be fine as it is. */
  level: 'problem' | 'hint'
  message: string
  /** The page that was open, if any. */
  page: string | null
  /** Where the mistake is, if that is known. */
  path: string | null
  line: number | null
}

export interface Report {
  passed: boolean
  outdated: boolean
  created_at: string
  checks: { name: 'files' | 'loading' | 'scripts' | 'phone' | 'controls'; done: boolean; problems: Finding[] }[]
  pages: { page: string; title: string; pictures: Partial<Record<Size, string>> }[]
  tried: number
  skipped: string[]
}

export type TestJob = Job<{ passed: boolean }>

export interface Testing {
  enabled: boolean
  latest: TestJob | null
  report: Report | null
}

const at = (projectId: string) => `/projects/${projectId}/tests`

export const getTesting = (projectId: string) => request<Testing>({ url: at(projectId) })

export const startTest = (projectId: string, key: string) =>
  request<TestJob>({ method: 'POST', url: at(projectId), headers: { 'Idempotency-Key': key } })
