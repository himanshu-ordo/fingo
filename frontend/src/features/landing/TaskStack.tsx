import { useEffect, useRef, useState } from 'react'
import { StepCards } from '../../components/StepCards'
import { formatSeconds, pileHeight } from '../../components/step-cards'
import { DEMO_GOAL, DEMO_STEPS, momentAt, totalSeconds, type Step } from './task-run'

const TICK_MS = 100

/** Counts up while `running`, and starts again from zero when `run` changes. */
function useElapsed(running: boolean, run: number, limit: number) {
  const [state, setState] = useState({ run, elapsed: 0 })
  const elapsed = state.run === run ? state.elapsed : 0
  const finished = elapsed >= limit

  useEffect(() => {
    if (!running || finished) return
    let last = performance.now()
    const timer = setInterval(() => {
      const now = performance.now()
      const passed = (now - last) / 1000
      last = now
      setState((old) => ({ run, elapsed: (old.run === run ? old.elapsed : 0) + passed }))
    }, TICK_MS)
    return () => clearInterval(timer)
  }, [running, finished, run])

  return elapsed
}

function Finished({ steps, onAgain }: { steps: Step[]; onAgain: () => void }) {
  return (
    <div className="glass arrive rounded-2xl p-6 text-white sm:p-8">
      <h3 className="font-display text-4xl font-medium">Done in {formatSeconds(totalSeconds(steps))}</h3>
      <ul className="mt-6 flex flex-wrap gap-2">
        {steps.map((step) => (
          <li key={step.title} className="flex items-center gap-2 rounded-full bg-white/15 px-4 py-2 text-sm">
            <svg aria-hidden viewBox="0 0 12 12" className="size-3 fill-none stroke-lime stroke-2">
              <path d="M1.5 6.5 4.5 9.5 10.5 2.5" />
            </svg>
            {step.title}
            <span className="tabular-nums opacity-85">{formatSeconds(step.seconds)}</span>
          </li>
        ))}
      </ul>
      <button
        type="button"
        onClick={onAgain}
        className="mt-8 min-h-11 rounded-full bg-white px-6 text-sm font-medium text-ink transition-colors hover:bg-paper"
      >
        Run again
      </button>
    </div>
  )
}

/** Plays through one demo task while it is on screen. */
export function TaskStack({ paused }: { paused: boolean }) {
  const root = useRef<HTMLDivElement>(null)
  const [visible, setVisible] = useState(false)
  const [run, setRun] = useState(0)
  const elapsed = useElapsed(visible && !paused, run, totalSeconds(DEMO_STEPS))
  const moment = momentAt(DEMO_STEPS, elapsed)
  const finished = moment.active === DEMO_STEPS.length

  useEffect(() => {
    if (!root.current || !('IntersectionObserver' in window)) return
    const observer = new IntersectionObserver(([entry]) => setVisible(entry.isIntersecting), { threshold: 0.35 })
    observer.observe(root.current)
    return () => observer.disconnect()
  }, [])

  return (
    <div ref={root}>
      <p className="mb-5 max-w-prose rounded-2xl rounded-bl-sm bg-white px-5 py-3 text-ink">{DEMO_GOAL}</p>
      {/* The height never changes, so the page does not jump as cards move. */}
      <div style={{ height: pileHeight(DEMO_STEPS.length) }}>
        {finished ? (
          <Finished steps={DEMO_STEPS} onAgain={() => setRun(run + 1)} />
        ) : (
          <StepCards steps={DEMO_STEPS} {...moment} />
        )}
      </div>
      <p role="status" className="sr-only">
        {visible && (finished ? 'The demo task is done' : DEMO_STEPS[moment.active].title)}
      </p>
    </div>
  )
}
