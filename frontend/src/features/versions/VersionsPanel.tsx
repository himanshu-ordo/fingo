import { useEffect, useState } from 'react'
import { ConfirmDialog } from '../../components/ConfirmDialog'
import { Button, Problem } from '../../components/ui'
import { toFormErrors } from '../../lib/api'
import type { ProjectFile } from '../files/api'
import { deleteVersion, describe, getChanges, listVersions, restoreVersion, saveVersion, type Version } from './api'

const LABELS: Record<Version['kind'], string> = {
  saved: 'Saved by you',
  built: 'Built by FINGO',
  before_change: 'Before a change by FINGO',
  changed: 'Changed by FINGO',
  before_restore: 'Before you went back to another version',
}
const SHORT = 4
const when = new Intl.DateTimeFormat('en', { dateStyle: 'medium', timeStyle: 'short' })

interface Props {
  projectId: string
  /** The list is loaded again whenever these change. */
  files: ProjectFile[] | null
  /** Why the files cannot be replaced right now. */
  blocked: string | null
  onRestored: () => void
}

export function VersionsPanel({ projectId, files, blocked, onRestored }: Props) {
  const [versions, setVersions] = useState<Version[] | null>(null)
  const [all, setAll] = useState(false)
  const [busy, setBusy] = useState(false)
  // Shown only while the files are the same as in this version.
  const [news, setNews] = useState<{ text: string; number?: number } | null>(null)
  const [error, setError] = useState<string | null>(null)

  useEffect(() => {
    if (!files) return
    let current = true
    listVersions(projectId).then(
      (next) => current && setVersions(next),
      (cause: unknown) => current && setError(`The versions did not load. ${toFormErrors(cause).form}`),
    )
    return () => {
      current = false
    }
  }, [projectId, files])

  if (!files || !versions || (files.length === 0 && versions.length === 0)) {
    return error ? <Problem>{error}</Problem> : null
  }

  const save = async () => {
    setBusy(true)
    setError(null)
    try {
      const { number } = await saveVersion(projectId)
      setVersions(await listVersions(projectId))
      setNews({ text: `Saved as version ${number}.`, number })
    } catch (cause) {
      setError(toFormErrors(cause).form ?? 'There is nothing to save yet.')
    }
    setBusy(false)
  }

  const saved = versions.find((version) => version.current)
  return (
    <section aria-labelledby="versions" className="panel mt-6 p-5 sm:px-8 sm:py-6">
      <div className="flex flex-wrap items-center justify-between gap-4">
        <div className="max-w-xl">
          <h2 id="versions" className="font-display text-3xl font-medium">
            Versions
          </h2>
          <p className="mt-1">
            {saved
              ? `Your files are the same as in version ${saved.number}.`
              : 'Your files have changes that are in no version yet.'}
          </p>
        </div>
        <Button disabled={busy || Boolean(saved) || blocked !== null || files.length === 0} onClick={() => void save()}>
          {busy ? 'Saving…' : 'Save this version'}
        </Button>
      </div>
      {blocked && <p className="mt-3 text-sm">{blocked}</p>}
      <p role="status" className="text-sm not-empty:mt-3">
        {news?.number === saved?.number && news?.text}
      </p>
      {error && (
        <div className="mt-3">
          <Problem>{error}</Problem>
        </div>
      )}
      {versions.length > 0 && (
        <ul className="mt-4 divide-y divide-white/15 border-t border-white/15">
          {(all ? versions : versions.slice(0, SHORT)).map((version) => (
            <Row
              key={version.id}
              projectId={projectId}
              version={version}
              blocked={blocked !== null}
              onRestored={() => {
                setNews({ text: `You are back at version ${version.number}.`, number: version.number })
                onRestored()
              }}
              onDeleted={() => {
                setNews({ text: `Version ${version.number} is deleted.`, number: saved?.number })
                setVersions((old) => old && old.filter((one) => one.id !== version.id))
              }}
            />
          ))}
        </ul>
      )}
      {versions.length > SHORT && (
        <Button tone="quiet" className="mt-2 -ml-6" onClick={() => setAll(!all)}>
          {all ? 'Show fewer' : `Show all ${versions.length} versions`}
        </Button>
      )}
    </section>
  )
}

interface RowProps {
  projectId: string
  version: Version
  blocked: boolean
  onRestored: () => void
  onDeleted: () => void
}

function Row({ projectId, version, blocked, onRestored, onDeleted }: RowProps) {
  const [changes, setChanges] = useState<string | null>(null)
  const { id, number, kind, note, current } = version
  return (
    <li className="flex flex-wrap items-center gap-x-6 gap-y-1 py-3">
      <div className="min-w-0 grow basis-64">
        <p className="font-medium">
          Version {number}
          {current && <span className="ml-3 rounded-full bg-white/20 px-2.5 py-0.5 text-sm">Now</span>}
        </p>
        <p className="text-sm">
          {LABELS[kind]}, {when.format(new Date(version.created_at))}
        </p>
        {note && <p className="line-clamp-2 text-sm wrap-anywhere opacity-85">{note}</p>}
      </div>
      <div className="flex max-sm:-ml-6">
        {!current && (
          <ConfirmDialog
            action="Go back"
            busy="Going back…"
            keep="Stay here"
            title={`Go back to version ${number}?`}
            dangerous={false}
            disabled={blocked}
            onOpen={() => {
              setChanges(null)
              getChanges(projectId, id).then(
                (found) => setChanges(describe(found)),
                () => setChanges('FINGO could not find out what this changes.'),
              )
            }}
            onConfirm={async () => {
              await restoreVersion(projectId, id)
              onRestored()
            }}
          >
            {changes ?? 'Looking at the files…'} Your files as they are now stay available as a version.
          </ConfirmDialog>
        )}
        <ConfirmDialog
          action="Delete"
          busy="Deleting…"
          keep="Keep it"
          title={`Delete version ${number}?`}
          onConfirm={async () => {
            await deleteVersion(projectId, id)
            onDeleted()
          }}
        >
          Your files stay as they are, but you cannot go back to this version any more.
        </ConfirmDialog>
      </div>
    </li>
  )
}
