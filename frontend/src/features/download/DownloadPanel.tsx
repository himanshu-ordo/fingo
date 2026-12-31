import { useEffect, useRef, useState } from 'react'
import { Button, Problem } from '../../components/ui'
import { ApiError, toFormErrors } from '../../lib/api'
import { formatSize } from '../files/api'
import { waitForJob } from '../jobs/api'
import { follow, getLink, startExport, type Export } from './api'

interface Props {
  projectId: string
  unsaved: boolean
}

export function DownloadPanel({ projectId, unsaved }: Props) {
  const [busy, setBusy] = useState(false)
  const [done, setDone] = useState<Export | null>(null)
  const [error, setError] = useState<string | null>(null)
  // Kept until the API has answered, so that a second try after a lost reply starts no second job.
  const key = useRef<string | null>(null)
  const abort = useRef<AbortController | null>(null)
  useEffect(() => () => abort.current?.abort(), [])

  const download = async () => {
    abort.current = new AbortController()
    const { signal } = abort.current
    key.current ??= crypto.randomUUID()
    setBusy(true)
    setDone(null)
    setError(null)
    try {
      const job = await startExport(projectId, key.current)
      key.current = null
      const result = await waitForJob(job, signal)
      const { url } = await getLink(projectId, result.export_id)
      if (signal.aborted) return
      follow(url)
      setDone(result)
    } catch (cause) {
      if (signal.aborted) return
      if (cause instanceof ApiError && cause.status !== null) key.current = null
      setError(toFormErrors(cause).form)
    }
    setBusy(false)
  }

  return (
    <section aria-labelledby="download" className="panel mt-6 p-5 sm:px-8 sm:py-6">
      <div className="flex flex-wrap items-center justify-between gap-4">
        <div className="max-w-xl">
          <h2 id="download" className="font-display text-3xl font-medium">
            Download
          </h2>
          <p className="mt-1">
            Your whole website as a ZIP file. Open index.html to see it, or put the files on any web host.
            {unsaved && ' Changes that you have not saved are not in it.'}
          </p>
        </div>
        <Button disabled={busy} onClick={() => void download()}>
          {busy ? 'Packing…' : 'Download ZIP'}
        </Button>
      </div>
      <div role="status" className="not-empty:mt-5">
        {done && (
          <>
            <p className="wrap-anywhere">
              <span className="font-medium">{done.name}</span> is in your downloads: {done.files}{' '}
              {done.files === 1 ? 'file' : 'files'}, {formatSize(done.size)}.
            </p>
            {done.needs_server && (
              <p className="mt-1 max-w-xl text-sm">
                Parts of this website need a web host. They do not work when you open index.html from your computer,
                because the site uses links that start with “/” or script modules.
              </p>
            )}
          </>
        )}
      </div>
      {error && (
        <div className="mt-5">
          <Problem>{error}</Problem>
        </div>
      )}
    </section>
  )
}
