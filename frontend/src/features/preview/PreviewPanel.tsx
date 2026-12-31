import { useState } from 'react'
import { buttonClass } from '../../components/button-class'
import { Button, Problem } from '../../components/ui'
import type { ProjectFile } from '../files/api'
import { usePreview } from './usePreview'

/** Without allow-same-origin, the website inside has no identity: it cannot use FINGO's cookies or
    storage, or see this page. The same list is in execution/app/pages.py. */
const SANDBOX = 'allow-scripts allow-forms allow-modals allow-popups allow-popups-to-escape-sandbox'

const SIZES = { computer: 'Computer', phone: 'Phone' } as const

export function PreviewPanel({ projectId, files }: { projectId: string; files: ProjectFile[] }) {
  const { frame, possible, shown, loading, error, page, problems, refresh, onLoad } = usePreview(projectId, files)
  const [size, setSize] = useState<keyof typeof SIZES>('computer')
  if (files.length === 0) return null

  return (
    <section aria-labelledby="preview" className="panel mt-10 p-5 sm:px-8 sm:py-6">
      <div className="flex flex-wrap items-center justify-between gap-x-6 gap-y-3">
        <div className="min-w-0">
          <h2 id="preview" className="font-display text-3xl font-medium">
            Preview
          </h2>
          <p className="mt-1 text-sm">
            {possible ? 'Shows your saved files.' : 'Add a file called index.html to see your website here.'}
          </p>
        </div>
        {possible && (
          <div className="flex flex-wrap items-center max-sm:-ml-3">
            <div role="group" aria-label="Screen size" className="mr-2 flex rounded-full bg-white/10 p-0.5 max-sm:hidden">
              {(Object.keys(SIZES) as (keyof typeof SIZES)[]).map((name) => (
                <button
                  key={name}
                  type="button"
                  aria-pressed={size === name}
                  onClick={() => setSize(name)}
                  className="min-h-10 rounded-full px-4 text-sm font-medium aria-pressed:bg-white aria-pressed:text-ink"
                >
                  {SIZES[name]}
                </button>
              ))}
            </div>
            <Button tone="quiet" className="px-4!" onClick={refresh}>
              Refresh
            </Button>
            {shown && (
              <a href={shown.url} target="_blank" rel="noopener noreferrer" className={`${buttonClass('quiet')} px-4!`}>
                Open in new tab
              </a>
            )}
          </div>
        )}
      </div>

      {error && (
        <div className="mt-4 flex flex-wrap items-center gap-3">
          <Problem>{error}</Problem>
          <Button onClick={refresh}>Try again</Button>
        </div>
      )}
      {possible && (
        <div
          className={`relative mx-auto mt-4 overflow-hidden rounded-lg bg-white text-ink ${
            size === 'phone' ? 'max-w-[390px]' : ''
          }`}
        >
          <p className="truncate border-b border-line bg-paper px-4 py-2 font-mono text-sm" aria-label="Page">
            {page}
          </p>
          <div className="relative h-[70vh] min-h-96">
            {shown && !error && (
              <iframe
                ref={frame}
                src={shown.src}
                title="Preview of your website"
                sandbox={SANDBOX}
                referrerPolicy="no-referrer"
                onLoad={onLoad}
                className="size-full"
              />
            )}
            <p
              role="status"
              className="pointer-events-none absolute inset-x-0 top-0 grid h-full place-content-center bg-white/80 empty:hidden"
            >
              {loading && !error && 'Loading the preview…'}
            </p>
          </div>
        </div>
      )}
      {problems.length > 0 && (
        <div className="mt-4">
          <h3 className="font-medium">
            {problems.length === 1 ? 'The website reported a problem:' : `The website reported ${problems.length} problems:`}
          </h3>
          <ul className="mt-2 grid gap-1 text-sm">
            {problems.map((problem, index) => (
              <li key={index} className="wrap-anywhere">
                <span className="font-mono">
                  {problem.file || problem.page}
                  {problem.line > 0 && `, line ${problem.line}`}:{' '}
                </span>
                {problem.message}
              </li>
            ))}
          </ul>
        </div>
      )}
    </section>
  )
}
