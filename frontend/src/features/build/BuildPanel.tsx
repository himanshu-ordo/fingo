import { useEffect, useState } from 'react'
import { formatSeconds, pileHeight } from '../../components/step-cards'
import { StepCards } from '../../components/StepCards'
import { Button, Problem } from '../../components/ui'
import type { Job } from '../jobs/api'
import type { Built } from './api'
import type { useBuild } from './useBuild'

const STAGES = [
  { stage: 'understanding', title: 'Understanding' },
  { stage: 'planning', title: 'Planning' },
  { stage: 'writing', title: 'Writing files' },
  { stage: 'checking', title: 'Verifying' },
]

interface Props {
  build: ReturnType<typeof useBuild>
  /** The project has no text files, so FINGO can still build it. */
  empty: boolean
}

export function BuildPanel({ build, empty }: Props) {
  const { builder, job, starting, built, error, start } = build
  if (job) return <Building job={job} />
  if (built) return <Finished built={built} />
  if (!empty || !builder?.enabled) return error && empty ? <Problem>{error}</Problem> : null
  return (
    <section aria-labelledby="build" className="panel p-5 sm:px-8 sm:py-7">
      <div className="flex flex-wrap items-center justify-between gap-x-10 gap-y-5">
        <div className="max-w-xl">
          <h2 id="build" className="font-display text-3xl font-medium">
            Build this website
          </h2>
          <p className="mt-1">
            FINGO writes the pages, styles and scripts from your description. To use your own pictures, upload them
            first.
          </p>
          {builder.sent_to && (
            <p className="mt-3 text-sm">
              Your description is sent to {builder.sent_to}. People there may read it and use it to improve their
              products, so leave out personal and confidential details.
            </p>
          )}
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
}

function Building({ job }: { job: Job<Built> }) {
  const active = Math.max(
    STAGES.findIndex(({ stage }) => stage === job.progress?.stage),
    0,
  )
  const steps = STAGES.map(({ stage, title }) => ({ title, seconds: job.progress?.seconds[stage] }))
  return (
    <section aria-labelledby="build" className="mx-auto w-full max-w-2xl">
      <h2 id="build" className="font-display text-3xl font-medium">
        FINGO is building your website
      </h2>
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

function Finished({ built }: { built: Built }) {
  const total = Object.values(built.seconds).reduce((sum, seconds) => sum + seconds, 0)
  return (
    <section aria-labelledby="build" className="panel arrive p-5 sm:px-8 sm:py-7">
      <h2 id="build" className="font-display text-3xl font-medium">
        Done in {formatSeconds(total)}
      </h2>
      <p role="status" className="mt-1 max-w-prose wrap-anywhere">
        {built.summary || 'Your website is ready.'} You can find its {built.files.length}{' '}
        {built.files.length === 1 ? 'file' : 'files'} below.
      </p>
      <p className="mt-3 text-sm">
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
    </section>
  )
}
