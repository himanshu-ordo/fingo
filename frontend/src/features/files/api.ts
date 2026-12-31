import { request } from '../../lib/api'

export interface ProjectFile {
  id: string
  path: string
  kind: 'text' | 'asset'
  content_type: string
  size: number
  version: number
  updated_at: string
}

/** A text file has `content`. An asset has a `url` that works for a few minutes. */
export interface OpenedFile extends ProjectFile {
  content: string | null
  url: string | null
}

const at = (projectId: string, rest = '') => `/projects/${projectId}/files${rest}`

export const listFiles = (projectId: string) => request<ProjectFile[]>({ url: at(projectId) })

export const openFile = (projectId: string, id: string) =>
  request<OpenedFile>({ url: at(projectId, `/${id}`) })

export const createFile = (projectId: string, path: string) =>
  request<OpenedFile>({ method: 'POST', url: at(projectId), data: { path, content: '' } })

/** `version` is the one the change is based on. The API answers 409 if there is a newer one. */
export const changeFile = (
  projectId: string,
  id: string,
  data: { version: number; path?: string; content?: string },
) => request<ProjectFile>({ method: 'PATCH', url: at(projectId, `/${id}`), data })

export const deleteFile = (projectId: string, id: string) =>
  request<void>({ method: 'DELETE', url: at(projectId, `/${id}`) })

export function uploadFile(projectId: string, file: File) {
  const data = new FormData()
  data.append('path', uploadPath(file.name))
  data.append('file', file)
  return request<ProjectFile>({ method: 'POST', url: at(projectId, '/upload'), data, timeout: 120_000 })
}

const TEXT = /\.(html|css|js|json|svg|txt|md)$/i

/** Turns a file name from someone's computer into a path the API accepts. */
export function uploadPath(name: string) {
  const dot = name.lastIndexOf('.')
  const clean = (text: string) =>
    text
      .normalize('NFD')
      .replace(/[^A-Za-z0-9._-]+/g, '-')
      .replace(/^[.-]+|[.-]+$/g, '')
  const base = clean(dot > 0 ? name.slice(0, dot) : name) || 'file'
  const path = dot > 0 ? `${base}.${clean(name.slice(dot + 1)).toLowerCase()}` : base
  return TEXT.test(path) ? path : `images/${path}`
}

export function formatSize(bytes: number) {
  if (bytes < 1024) return `${bytes} B`
  if (bytes < 1024 * 1024) return `${Math.round(bytes / 1024)} KB`
  return `${(bytes / 1024 / 1024).toFixed(1)} MB`
}
