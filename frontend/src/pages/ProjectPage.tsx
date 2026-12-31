import { useEffect, useRef, useState } from 'react'
import { Link, useNavigate, useParams } from 'react-router'
import { AppHeader } from '../components/AppHeader'
import { Button, Problem } from '../components/ui'
import { deleteProject, formatDate, getProject, type Project } from '../features/projects/api'
import { ApiError, toFormErrors } from '../lib/api'

function DeleteProject({ project }: { project: Project }) {
  const navigate = useNavigate()
  const dialog = useRef<HTMLDialogElement>(null)
  const [busy, setBusy] = useState(false)
  const [error, setError] = useState<string | null>(null)

  const confirm = async () => {
    setBusy(true)
    try {
      await deleteProject(project.id)
      await navigate('/projects', { replace: true })
    } catch (cause) {
      setError(toFormErrors(cause).form)
      setBusy(false)
    }
  }

  return (
    <>
      <Button tone="quiet" onClick={() => dialog.current?.showModal()}>
        Delete project
      </Button>
      <dialog
        ref={dialog}
        aria-labelledby="delete-title"
        className="m-auto w-[min(26rem,calc(100vw-3rem))] rounded-2xl bg-paper p-7 text-ink backdrop:bg-deep/60"
      >
        <h2 id="delete-title" className="font-display text-3xl font-medium wrap-anywhere">
          Delete {project.name}?
        </h2>
        <p className="mt-3 text-ink-soft">This removes the project for good. You cannot undo it.</p>
        {error && (
          <div className="mt-4">
            <Problem>{error}</Problem>
          </div>
        )}
        <div className="mt-6 flex flex-wrap justify-end gap-2">
          <Button tone="quiet" onClick={() => dialog.current?.close()}>
            Keep project
          </Button>
          <Button tone="danger" disabled={busy} onClick={() => void confirm()}>
            {busy ? 'Deleting…' : 'Delete project'}
          </Button>
        </div>
      </dialog>
    </>
  )
}

export function ProjectPage() {
  const { id = '' } = useParams()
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
              <DeleteProject project={project} />
            </div>
            <p className="mt-6 max-w-prose leading-relaxed whitespace-pre-wrap wrap-anywhere">{project.goal}</p>
          </>
        )}
      </main>
    </>
  )
}
