import { request } from '../../lib/api'

export interface Version {
  id: string
  number: number
  kind: 'saved' | 'built' | 'before_change' | 'changed' | 'before_restore'
  note: string
  files: number
  /** The project's files are exactly these right now. */
  current: boolean
  created_at: string
}

/** What going back to a version does to the files. */
export interface Changes {
  added: string[]
  changed: string[]
  removed: string[]
}

const at = (projectId: string, rest = '') => `/projects/${projectId}/snapshots${rest}`

export const listVersions = (projectId: string) => request<Version[]>({ url: at(projectId) })

export const getChanges = (projectId: string, id: string) =>
  request<Version & { changes: Changes }>({ url: at(projectId, `/${id}`) }).then(({ changes }) => changes)

export const saveVersion = (projectId: string) => request<Version>({ method: 'POST', url: at(projectId) })

export const restoreVersion = (projectId: string, id: string) =>
  request<Version>({ method: 'POST', url: at(projectId, `/${id}/restore`) })

export const deleteVersion = (projectId: string, id: string) =>
  request<void>({ method: 'DELETE', url: at(projectId, `/${id}`) })

const MOST = 5

const names = (paths: string[]) =>
  paths.length > MOST ? `${paths.slice(0, MOST).join(', ')} and ${paths.length - MOST} more` : paths.join(', ')

export function describe({ added, changed, removed }: Changes) {
  const parts = [
    changed.length && `Changes ${names(changed)}.`,
    added.length && `Brings back ${names(added)}.`,
    removed.length && `Removes ${names(removed)}.`,
  ].filter(Boolean)
  return parts.length ? parts.join(' ') : 'Your files are already the same as in this version.'
}
