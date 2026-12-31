import { useEffect, useState, type ReactNode } from 'react'
import { formatSeconds, pileHeight } from '../../components/step-cards'
import { StepCards } from '../../components/StepCards'
import { Button, Problem } from '../../components/ui'
import { toFormErrors } from '../../lib/api'
import type { Job } from '../jobs/api'
import { restoreVersion } from '../versions/api'
import type { Built } from './api'
import type { useBuild } from './useBuild'

const STAGES = [
  { stage: 'understanding', title: 'Understanding' },
  { stage: 'planning', title: 'Planning' },
  { stage: 'writing', title: 'Writing files' },
  { stage: 'checking', title: 'Verifying' },
]

interface Props {
  projectId: string
  build: ReturnType<typeof useBuild>
  /** The project has no text files, so there is nothing to change yet. */
  empty: boolean
  unsaved: boolean
  onUndone: () => void
}

export function BuildPanel({ projectId, build, empty, unsaved, onUndone }: Props) {
  const { builder, job, starting, built, done, instruction, error, start, forget } = build
  if (job) return <Building job={job} instruction={instruction} />
  if (!builder) return error ? <Problem>{error}</Problem> : null
  const notice = builder.sent_to && (
    <p className="mt-3 text-sm">
      {empty ? 'Your description is' : 'Your request and the text of your files are'} sent to {builder.sent_to}. People
      there may read it and use it to improve their products, so leave out personal and confidential details.
    </p>
  )
  return (
    <>
      {built && (
        <Finished
          built={built}
          unsaved={unsaved}
          onUndo={async (version) => {
            await restoreVersion(projectId, version)
            forget()
            onUndone()
          }}
        />
      )}
      {!builder.enabled ? null : empty ? (
        !built && (
          <section aria-labelledby="build" className="panel p-5 sm:px-8 sm:py-7">
            <div className="flex flex-wrap items-center justify-between gap-x-10 gap-y-5">
              <div className="max-w-xl">
                <h2 id="build" className="font-display text-3xl font-medium">
                  Build this website
                </h2>
                <p className="mt-1">
                  FINGO writes the pages, styles and scripts from your description. To use your own pictures, upload
                  them first.
                </p>
                {notice}
              </div>
              <Button disabled={starting} onClick={() => void start()}>
                {starting ? 'Starting…' : error ? 'Try again' : 'Build my website'}
              </Button>
            </div>
            {error && (
              <div className="mt-5">
                <Problem>{error}</Problem>
              </div>
            )}
          </section>
        )
      ) : (
        <ChangeForm key={done} start={start} first={instruction} {...{ starting, unsaved, error, notice }} />
      )}
    </>
  )
}

interface ChangeFormProps {
  start: (request: string) => Promise<void>
  /** A request that did not work, so that nobody has to type it again. */
  first: string
  starting: boolean
  unsaved: boolean
  error: string | null
  notice: ReactNode
}

function ChangeForm({ start, first, starting, unsaved, error, notice }: ChangeFormProps) {
  const [request, setRequest] = useState(first)
  const ready = request.trim() !== '' && !unsaved && !starting
  return (
    <section className="panel p-5 sm:px-8 sm:py-7">
      <form
        onSubmit={(event) => {
          event.preventDefault()
          if (ready) void start(request.trim())
        }}
      >
        <h2 className="font-display text-3xl font-medium">
          <label htmlFor="change-request">
            What should FINGO change?
          </label>
        </h2>
        <textarea
          id="change-request"
          aria-describedby="change-hint"
          rows={3}
          maxLength={2000}
          value={request}
          onChange={(event) => setRequest(event.target.value)}
          className="mt-3 block w-full resize-y rounded-lg border border-line bg-white px-4 py-3 text-base text-ink"
        />
        <div className="mt-4 flex flex-wrap items-start justify-between gap-x-10 gap-y-4">
          <div id="change-hint" className="max-w-xl">
            <p>
              {unsaved
                ? 'Save your open changes first, so that FINGO works with your newest files.'
                : 'Your files are kept as a version before anything changes, so you can always go back.'}
            </p>
            {notice}
          </div>
          <Button type="submit" disabled={!ready}>
            {starting ? 'Starting…' : 'Change my website'}
          </Button>
        </div>
      </form>
      {error && (
        <div className="mt-5">
          <Problem>{error}</Problem>
        </div>
      )}
    </section>
  )
}

function Building({ job, instruction }: { job: Job<Built>; instruction: string }) {
  const active = Math.max(
    STAGES.findIndex(({ stage }) => stage === job.progress?.stage),
    0,
  )
  const steps = STAGES.map(({ stage, title }) => ({ title, seconds: job.progress?.seconds[stage] }))
  return (
    <section aria-labelledby="build" className="mx-auto w-full max-w-2xl">
      <h2 id="build" className="font-display text-3xl font-medium">
        {instruction ? 'FINGO is changing your website' : 'FINGO is building your website'}
      </h2>
      {instruction && <p className="mt-2 line-clamp-3 wrap-anywhere">“{instruction}”</p>}
      <p className="mt-1 mb-5">This takes a minute or two. You can leave this page, and FINGO goes on.</p>
      <div style={{ height: pileHeight(STAGES.length) }}>
        <Timed key={active} steps={steps} active={active} line={job.progress?.line ?? 'Waiting to start'} />
      </div>
      <p role="status" className="sr-only">
        {STAGES[active].title}
      </p>
    </section>
  )
}

/** Counts from zero for each step, because the API only knows how long finished ones took. */
function Timed(props: { steps: { title: string; seconds?: number }[]; active: number; line: string }) {
  const [seconds, setSeconds] = useState(0)
  useEffect(() => {
    const start = performance.now()
    const timer = setInterval(() => setSeconds((performance.now() - start) / 1000), 100)
    return () => clearInterval(timer)
  }, [])
  return <StepCards {...props} seconds={seconds} />
}

interface FinishedProps {
  built: Built
  unsaved: boolean
  onUndo: (version: string) => Promise<void>
}

function Finished({ built, unsaved, onUndo }: FinishedProps) {
  const [undoing, setUndoing] = useState(false)
  const [error, setError] = useState<string | null>(null)
  const { undo, deleted = [] } = built
  const total = Object.values(built.seconds).reduce((sum, seconds) => sum + seconds, 0)
  return (
    <section aria-labelledby="done" className="panel arrive p-5 sm:px-8 sm:py-7">
      <div className="flex flex-wrap items-start justify-between gap-4">
        <h2 id="done" className="font-display text-3xl font-medium">
          Done in {formatSeconds(total)}
        </h2>
        {undo && (
          <Button
            tone="quiet"
            disabled={undoing || unsaved}
            onClick={() => {
              setUndoing(true)
              onUndo(undo).catch((cause: unknown) => {
                setError(toFormErrors(cause).form)
                setUndoing(false)
              })
            }}
          >
            {undoing ? 'Undoing…' : 'Undo this change'}
          </Button>
        )}
      </div>
      <p role="status" className="mt-1 max-w-prose wrap-anywhere">
        {built.summary || (undo ? 'Your website is changed.' : 'Your website is ready.')}
      </p>
      <p className="mt-2 text-sm wrap-anywhere">
        {built.files.length > 0 && `${undo ? 'Changed' : 'Written'}: ${built.files.join(', ')}. `}
        {deleted.length > 0 && `Deleted: ${deleted.join(', ')}.`}
      </p>
      <p className="mt-2 text-sm">
        The AI can make up details. Check names, prices and times before you use the website.
      </p>
      {built.problems.length > 0 && (
        <>
          <p className="mt-4 font-medium">FINGO could not fix everything:</p>
          <ul className="mt-2 grid gap-2">
            {built.problems.map((problem, index) => (
              <li key={index} className="wrap-anywhere">
                {problem.path && <span className="font-mono text-sm">{problem.path}: </span>}
                {problem.message}
              </li>
            ))}
          </ul>
        </>
      )}
      {error && (
        <div className="mt-4">
          <Problem>{error}</Problem>
        </div>
      )}
    </section>
  )
}
