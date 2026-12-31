import type { EditorState } from '@codemirror/state'
import { lazy, Suspense, useCallback, useEffect, useRef, useState, type ChangeEvent, type FormEvent } from 'react'
import { useBlocker } from 'react-router'
import { ConfirmDialog } from '../../components/ConfirmDialog'
import { Button, Field, Problem } from '../../components/ui'
import { ApiError, toFormErrors } from '../../lib/api'
import {
  changeFile,
  createFile,
  deleteFile,
  formatSize,
  listFiles,
  openFile,
  uploadFile,
  type OpenedFile,
  type ProjectFile,
} from './api'
import { FileTree } from './FileTree'

const Editor = lazy(() => import('./Editor'))

/** Every message of an error in one line, for places without separate fields. */
const allMessages = (cause: unknown) => {
  const { form, fields } = toFormErrors(cause)
  return form ?? Object.values(fields).flat().join(' ')
}

interface Draft {
  text: string
  /** The version this text started from. Saving over a newer one has to be a choice. */
  version: number
}

interface Props {
  projectId: string
  /** FINGO is writing files, so the user should not. */
  locked: boolean
  /** Goes up when files were changed by something other than this panel. */
  revision: number
  onFiles: (files: ProjectFile[]) => void
  onUnsaved: (unsaved: boolean) => void
}

export function FilesPanel({ projectId, locked, revision, onFiles, onUnsaved }: Props) {
  const [files, setFiles] = useState<ProjectFile[] | null>(null)
  const [opened, setOpened] = useState<OpenedFile | null>(null)
  // Text that is not saved yet, by file, so that switching files loses nothing.
  const [drafts, setDrafts] = useState<Record<string, Draft>>({})
  const [form, setForm] = useState<'new' | 'rename' | null>(null)
  const [busy, setBusy] = useState<string | null>(null)
  const [problem, setProblem] = useState<string | null>(null)
  const picker = useRef<HTMLInputElement>(null)
  const wanted = useRef<string | null>(null)
  const [states] = useState(() => new Map<string, EditorState>())

  const refresh = useCallback(async () => {
    try {
      const next = await listFiles(projectId)
      setFiles(next)
      onFiles(next)
      return next
    } catch (cause) {
      setProblem(`The files did not load. ${allMessages(cause)}`)
    }
  }, [projectId, onFiles])

  const openedPath = useRef<string | null>(null)
  useEffect(() => {
    openedPath.current = opened?.path ?? null
  }, [opened])
  useEffect(() => {
    // Going back to a version can replace a file by a new one with the same path.
    const reload = async () => {
      const next = await refresh()
      const path = openedPath.current
      if (!next || !path) return
      const file = next.find((one) => one.path === path)
      wanted.current = file?.id ?? null
      const content = file ? await openFile(projectId, file.id).catch(() => null) : null
      if (wanted.current === (file?.id ?? null)) setOpened(content)
    }
    void reload()
  }, [projectId, refresh, revision])

  const unsaved = Object.keys(drafts).length > 0
  const draft = opened && drafts[opened.id]
  // `opened` is always the newest version seen, so an older draft means someone else saved.
  const conflict = Boolean(draft && draft.version < opened.version)
  useWarnBeforeLeaving(unsaved)
  useEffect(() => onUnsaved(unsaved), [onUnsaved, unsaved])

  const open = async (id: string) => {
    wanted.current = id
    setForm(null)
    setProblem(null)
    try {
      const file = await openFile(projectId, id)
      // Another file may have been clicked while this one was loading.
      if (wanted.current === id) setOpened(file)
    } catch (cause) {
      setProblem(allMessages(cause))
      void refresh()
    }
  }

  const forget = (id: string) => setDrafts((old) => without(old, id))

  const edit = (text: string) => {
    if (!opened) return
    if (text === opened.content) forget(opened.id)
    else {
      setDrafts((old) => ({
        ...old,
        [opened.id]: { text, version: old[opened.id]?.version ?? opened.version },
      }))
    }
  }

  /** `version` is the one being replaced: normally the draft's own. */
  const save = async (version = draft?.version) => {
    if (!opened || !draft || !version || busy || locked) return
    const content = draft.text
    setBusy('Saving…')
    setProblem(null)
    try {
      const saved = await changeFile(projectId, opened.id, { version, content })
      setOpened((now) => (now?.id === saved.id ? { ...now, ...saved, content } : now))
      // Keeps what was typed while the save was on its way.
      setDrafts((old) =>
        old[saved.id]?.text === content
          ? without(old, saved.id)
          : { ...old, [saved.id]: { ...old[saved.id], version: saved.version } },
      )
      await refresh()
    } catch (cause) {
      // With the newer version loaded, the panel shows the choice between the two.
      if (cause instanceof ApiError && cause.code === 'version_conflict') await open(opened.id)
      else setProblem(`Not saved. ${allMessages(cause)}`)
    }
    setBusy(null)
  }

  const upload = async (event: ChangeEvent<HTMLInputElement>) => {
    const picked = [...(event.target.files ?? [])]
    event.target.value = '' // So that the same file can be chosen again.
    const failed: string[] = []
    setProblem(null)
    for (const [index, file] of picked.entries()) {
      setBusy(picked.length > 1 ? `Uploading ${index + 1} of ${picked.length}…` : 'Uploading…')
      try {
        await uploadFile(projectId, file)
      } catch (cause) {
        failed.push(`${file.name}: ${allMessages(cause)}`)
      }
    }
    setBusy(null)
    if (failed.length) setProblem(failed.join(' '))
    await refresh()
  }

  const remove = async () => {
    if (!opened) return
    await deleteFile(projectId, opened.id)
    forget(opened.id)
    setOpened(null)
    await refresh()
  }

  return (
    <section aria-labelledby="files" className="panel mt-10 grid md:grid-cols-[17rem_1fr]">
      <div className="border-white/15 p-5 max-md:border-b md:border-r">
        <h2 id="files" className="px-3 font-display text-3xl font-medium">
          Files
        </h2>
        <div className="my-3 flex gap-2 px-3">
          <Button
            tone="quiet"
            className="px-4!"
            disabled={locked}
            onClick={() => setForm(form === 'new' ? null : 'new')}
          >
            New file
          </Button>
          <Button tone="quiet" className="px-4!" disabled={busy !== null || locked} onClick={() => picker.current?.click()}>
            Upload
          </Button>
          <input ref={picker} type="file" multiple hidden aria-label="Upload files" onChange={(e) => void upload(e)} />
        </div>
        {!files ? (
          !problem && <p className="px-3 text-sm">Loading files…</p>
        ) : files.length === 0 ? (
          <p className="px-3 text-sm">{locked ? 'FINGO is writing the files.' : 'No files yet.'}</p>
        ) : (
          <FileTree
            files={files}
            current={opened?.id ?? null}
            unsaved={(id) => id in drafts}
            onOpen={(id) => void open(id)}
          />
        )}
      </div>

      <div className="flex min-h-[28rem] min-w-0 flex-col gap-4 p-5">
        <p role="status" className={busy ? 'text-sm' : 'sr-only'}>
          {busy}
        </p>
        {problem && <Problem>{problem}</Problem>}
        {form === 'new' && !locked ? (
          <PathForm
            key="new"
            label="File path"
            button="Create file"
            start={files?.length ? '' : 'index.html'}
            onCancel={() => setForm(null)}
            onSubmit={async (path) => {
              const file = await createFile(projectId, path)
              wanted.current = file.id
              setOpened(file)
              setForm(null)
              await refresh()
            }}
          />
        ) : !opened ? (
          <p className="m-auto max-w-xs text-center">Choose a file to see it here, or create a new one.</p>
        ) : (
          <>
            {form === 'rename' && !locked ? (
              <PathForm
                key={opened.id}
                label="New path"
                button="Rename"
                start={opened.path}
                onCancel={() => setForm(null)}
                onSubmit={async (path) => {
                  const file = await changeFile(projectId, opened.id, {
                    version: draft?.version ?? opened.version,
                    path,
                  })
                  setOpened({ ...opened, ...file })
                  if (draft) setDrafts({ ...drafts, [file.id]: { ...draft, version: file.version } })
                  setForm(null)
                  await refresh()
                }}
              />
            ) : (
              <div className="flex flex-wrap items-center gap-2">
                <h3 className="mr-auto min-w-0 font-mono text-sm wrap-anywhere">
                  {opened.path} <span className="opacity-85">({formatSize(opened.size)})</span>
                </h3>
                <Button tone="quiet" disabled={locked} onClick={() => setForm('rename')}>
                  Rename
                </Button>
                <ConfirmDialog
                  action="Delete file"
                  disabled={locked}
                  busy="Deleting…"
                  keep="Keep file"
                  title={`Delete ${opened.path}?`}
                  onConfirm={remove}
                >
                  You only get it back by going back to a version that has it.
                </ConfirmDialog>
                {opened.kind === 'text' && (
                  <Button
                    disabled={!draft || busy !== null || conflict || locked}
                    onClick={() => void save()}
                  >
                    Save
                  </Button>
                )}
              </div>
            )}
            {conflict && (
              <div role="alert" className="rounded-lg bg-[#fbe3de] px-4 py-3 text-sm text-[#842c1d]">
                <p>This file was changed somewhere else after you opened it. Your text is not saved yet.</p>
                <div className="mt-2 flex flex-wrap gap-x-5">
                  <button
                    type="button"
                    disabled={busy !== null || locked}
                    className="min-h-8 font-medium underline"
                    onClick={() => void save(opened.version)}
                  >
                    Save mine over it
                  </button>
                  <button type="button" className="min-h-8 font-medium underline" onClick={() => forget(opened.id)}>
                    Drop mine and load the newer one
                  </button>
                </div>
              </div>
            )}
            {opened.kind === 'text' ? (
              <div
                className="flex grow flex-col gap-2"
                onKeyDown={(event) => {
                  if ((event.metaKey || event.ctrlKey) && event.key.toLowerCase() === 's') {
                    event.preventDefault()
                    if (!conflict && !locked) void save()
                  }
                }}
              >
                <Suspense fallback={<p className="m-auto text-sm">Loading the editor…</p>}>
                  <Editor
                    key={opened.id}
                    id={opened.id}
                    path={opened.path}
                    value={draft?.text ?? opened.content ?? ''}
                    readOnly={locked}
                    onChange={edit}
                    states={states}
                  />
                </Suspense>
                <p id="editor-keys" className="text-sm opacity-85">
                  Tab indents. To leave the editor with the keyboard, press Escape and then Tab.
                </p>
              </div>
            ) : (
              <Asset file={opened} />
            )}
          </>
        )}
      </div>
    </section>
  )
}

const without = (drafts: Record<string, Draft>, id: string) =>
  Object.fromEntries(Object.entries(drafts).filter(([key]) => key !== id))

function Asset({ file }: { file: OpenedFile }) {
  if (!file.url) return null
  if (file.content_type.startsWith('image/')) {
    return <img src={file.url} alt={file.path} className="m-auto max-h-96 max-w-full rounded-lg bg-white/90" />
  }
  if (file.content_type.startsWith('video/')) {
    return <video src={file.url} controls className="m-auto max-h-96 max-w-full rounded-lg" />
  }
  return (
    <a href={file.url} className="m-auto underline underline-offset-4">
      Open this file
    </a>
  )
}

interface PathFormProps {
  label: string
  button: string
  start: string
  onSubmit: (path: string) => Promise<void>
  onCancel: () => void
}

function PathForm({ label, button, start, onSubmit, onCancel }: PathFormProps) {
  const [path, setPath] = useState(start)
  const [busy, setBusy] = useState(false)
  const [errors, setErrors] = useState<string[]>([])

  const submit = async (event: FormEvent) => {
    event.preventDefault()
    setBusy(true)
    try {
      await onSubmit(path.trim())
    } catch (cause) {
      setErrors([allMessages(cause)])
      setBusy(false)
    }
  }

  return (
    <form onSubmit={(event) => void submit(event)} noValidate className="grid max-w-md gap-4">
      <Field
        label={label}
        autoFocus
        autoCapitalize="off"
        spellCheck={false}
        value={path}
        onChange={(event) => setPath(event.target.value)}
        hint="Use / for folders, such as css/style.css."
        errors={errors}
      />
      <div className="flex gap-2">
        <Button type="submit" disabled={busy}>
          {button}
        </Button>
        <Button tone="quiet" onClick={onCancel}>
          Cancel
        </Button>
      </div>
    </form>
  )
}

function useWarnBeforeLeaving(unsaved: boolean) {
  const blocker = useBlocker(
    ({ nextLocation }) => unsaved && !(nextLocation.state as { deleted?: boolean } | null)?.deleted,
  )
  useEffect(() => {
    if (blocker.state !== 'blocked') return
    if (window.confirm('Some files are not saved. Leave and lose those changes?')) blocker.proceed()
    else blocker.reset()
  }, [blocker])
  useEffect(() => {
    if (!unsaved) return
    const warn = (event: BeforeUnloadEvent) => event.preventDefault()
    addEventListener('beforeunload', warn)
    return () => removeEventListener('beforeunload', warn)
  }, [unsaved])
}
