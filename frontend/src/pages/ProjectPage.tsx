import { useEffect, useState } from 'react'
import { Link, useNavigate, useParams } from 'react-router'
import { AppHeader } from '../components/AppHeader'
import { ConfirmDialog } from '../components/ConfirmDialog'
import { BuildPanel } from '../features/build/BuildPanel'
import { useBuild } from '../features/build/useBuild'
import { CheckFiles } from '../features/checks/CheckFiles'
import { FilesPanel } from '../features/files/FilesPanel'
import { deleteProject, formatDate, getProject, type Project } from '../features/projects/api'
import type { ApiError } from '../lib/api'

export function ProjectPage() {
  const { id = '' } = useParams()
  const navigate = useNavigate()
  const [project, setProject] = useState<Project | null>(null)
  const [error, setError] = useState<ApiError | null>(null)

  useEffect(() => {
    let current = true
    getProject(id).then(
      (next) => current && setProject(next),
      (cause: ApiError) => current && setError(cause),
    )
    return () => {
      current = false
    }
  }, [id])

  return (
    <>
      <AppHeader />
      <main className="mx-auto w-full max-w-6xl px-6 pt-2 pb-16">
        <Link to="/projects" className="text-sm font-medium underline underline-offset-4">
          All projects
        </Link>
        {error ? (
          <h1 className="mt-6 font-display text-4xl font-medium">
            {error.status === 404 ? 'This project does not exist' : error.message}
          </h1>
        ) : !project ? (
          <p role="status" className="mt-6">
            Loading project…
          </p>
        ) : (
          <>
            <div className="mt-6 flex flex-wrap items-start justify-between gap-4">
              <div className="min-w-0">
                <h1 className="font-display text-5xl leading-tight font-medium wrap-anywhere">{project.name}</h1>
                <p className="mt-1 text-sm">Created {formatDate(project.created_at)}</p>
              </div>
              <ConfirmDialog
                action="Delete project"
                busy="Deleting…"
                keep="Keep project"
                title={`Delete ${project.name}?`}
                onConfirm={async () => {
                  await deleteProject(project.id)
                  await navigate('/projects', { replace: true, state: { deleted: true } })
                }}
              >
                This removes the project and all its files for good. You cannot undo it.
              </ConfirmDialog>
            </div>
            <p className="mt-6 max-w-prose leading-relaxed whitespace-pre-wrap wrap-anywhere">{project.goal}</p>
            <Workspace projectId={project.id} />
          </>
        )}
      </main>
    </>
  )
}

function Workspace({ projectId }: { projectId: string }) {
  const build = useBuild(projectId)
  const [empty, setEmpty] = useState(false)
  return (
    <>
      <div className="mt-10 not-has-[>*]:hidden">
        <BuildPanel build={build} empty={empty} />
      </div>
      {/* A finished build adds files, so the list starts afresh. */}
      <FilesPanel
        key={build.built ? 'built' : 'before'}
        projectId={projectId}
        building={build.job !== null}
        onFiles={(files) => setEmpty(files.every((file) => file.kind !== 'text'))}
      />
      <CheckFiles projectId={projectId} />
    </>
  )
}
