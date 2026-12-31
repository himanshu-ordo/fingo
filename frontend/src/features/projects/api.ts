import { request, requestPage } from '../../lib/api'

export interface Project {
  id: string
  name: string
  goal: string
  created_at: string
  updated_at: string
}

export const listProjects = (page: number) => requestPage<Project>({ url: '/projects', params: { page } })

export const getProject = (id: string) => request<Project>({ url: `/projects/${id}` })

export const createProject = (data: Pick<Project, 'name' | 'goal'>) =>
  request<Project>({ method: 'POST', url: '/projects', data })

export const deleteProject = (id: string) => request<void>({ method: 'DELETE', url: `/projects/${id}` })

export const formatDate = (iso: string) =>
  new Intl.DateTimeFormat(undefined, { dateStyle: 'medium' }).format(new Date(iso))
