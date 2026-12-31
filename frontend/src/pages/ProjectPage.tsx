import { useEffect, useState } from 'react'
import { Link, useNavigate, useParams } from 'react-router'
import { AppHeader } from '../components/AppHeader'
import { ConfirmDialog } from '../components/ConfirmDialog'
import { BuildPanel } from '../features/build/BuildPanel'
import { useBuild } from '../features/build/useBuild'
import { DownloadPanel } from '../features/download/DownloadPanel'
import type { ProjectFile } from '../features/files/api'
import { FilesPanel } from '../features/files/FilesPanel'
import { deleteProject, formatDate, getProject, type Project } from '../features/projects/api'
import { PreviewPanel } from '../features/preview/PreviewPanel'
import { fixRequest } from '../features/testing/fix-request'
import { TestPanel } from '../features/testing/TestPanel'
import { VersionsPanel } from '../features/versions/VersionsPanel'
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
  const [files, setFiles] = useState<ProjectFile[] | null>(null)
  const [unsaved, setUnsaved] = useState(false)
  const [restored, setRestored] = useState(0)
  const working = build.job !== null || build.starting
  const onRestored = () => setRestored((count) => count + 1)
  return (
    <>
      <div className="mt-10 grid gap-6 not-has-[>*]:hidden">
        {files && (
          <BuildPanel
            projectId={projectId}
            build={build}
            empty={files.every((file) => file.kind !== 'text')}
            unsaved={unsaved}
            onUndone={onRestored}
          />
        )}
      </div>
      {files && <PreviewPanel projectId={projectId} files={files} />}
      {files && (
        <TestPanel
          projectId={projectId}
          files={files}
          unsaved={unsaved}
          onFix={
            build.builder?.enabled && !working
              ? (report) => {
                  void build.start(fixRequest(report))
                  scrollTo({ top: 0, behavior: 'smooth' })
                }
              : undefined
          }
        />
      )}
      {files && files.length > 0 && <DownloadPanel projectId={projectId} unsaved={unsaved} />}
      <FilesPanel
        projectId={projectId}
        locked={working}
        revision={build.done + restored}
        onFiles={setFiles}
        onUnsaved={setUnsaved}
      />
      <VersionsPanel
        projectId={projectId}
        files={files}
        blocked={
          working ? 'Wait until FINGO is done.' : unsaved ? 'Save your open changes first to use versions.' : null
        }
        onRestored={() => {
          build.forget() // Its undo button would no longer undo what it says.
          onRestored()
        }}
      />
    </>
  )
}
