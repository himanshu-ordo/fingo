import { useEffect, useRef, useState, type CSSProperties } from 'react'
import { DEMO_GOAL, DEMO_STEPS, momentAt, totalSeconds, type Moment, type Step } from './task-run'

const HEADER = 52 // How much of a finished card shows behind the one in front.
const OPEN = 148
const TICK_MS = 100
const DOTS = 32

const formatSeconds = (seconds: number) => `${seconds.toFixed(1)}s`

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

function DottedWave({ progress }: { progress: number }) {
  return (
    <div
      role="progressbar"
      aria-label="Step progress"
      aria-valuemin={0}
      aria-valuemax={100}
      aria-valuenow={Math.round(progress * 100)}
      className="flex h-7 items-center justify-between"
    >
      {Array.from({ length: DOTS }, (_, i) => (
        <span
          key={i}
          style={{ animationDelay: `${i * -0.11}s` }}
          className={`dot-wave size-1.5 rounded-full transition-colors duration-300 ${
            i / DOTS <= progress ? 'bg-lime' : 'bg-white/30'
          }`}
        />
      ))}
    </div>
  )
}

function Card({ step, index, moment }: { step: Step; index: number; moment: Moment }) {
  const { active } = moment
  const behind = Math.max(active - index, 0)
  const state = behind ? 'finished' : index === active ? 'active' : 'waiting'
  const top = state === 'waiting' ? active * HEADER + OPEN + 12 + (index - active - 1) * (HEADER + 8) : index * HEADER
  const style: CSSProperties = {
    transform: `translateY(${top}px) scale(${1 - Math.min(behind, 4) * 0.035})`,
    height: state === 'waiting' ? HEADER : state === 'active' ? OPEN : HEADER + 40,
    zIndex: index,
  }
  return (
    <li
      style={style}
      aria-current={state === 'active' ? 'step' : undefined}
      className={`glass spring absolute inset-x-0 top-0 origin-top overflow-hidden rounded-2xl px-5 text-white ${
        state === 'waiting' ? 'glass-faint' : ''
      }`}
    >
      <div className="flex h-[52px] items-center justify-between">
        <span className={state === 'active' ? 'font-display text-2xl font-semibold' : 'text-sm font-medium'}>
          {step.title}
        </span>
        <span className="text-sm tabular-nums">
          {state === 'finished' && formatSeconds(step.seconds)}
          {state === 'active' && formatSeconds(moment.seconds)}
          {state === 'waiting' && <span className="sr-only">Waiting</span>}
        </span>
      </div>
      {state === 'active' && (
        <div className="grid gap-4 pt-2">
          <DottedWave progress={moment.progress} />
          <p className="truncate font-mono text-sm">{moment.line}</p>
        </div>
      )}
    </li>
  )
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
      <div style={{ height: 4 * (HEADER + 8) + OPEN + 12 }}>
        {finished ? (
          <Finished steps={DEMO_STEPS} onAgain={() => setRun(run + 1)} />
        ) : (
          <ol className="relative">
            {DEMO_STEPS.map((step, index) => (
              <Card key={step.title} step={step} index={index} moment={moment} />
            ))}
          </ol>
        )}
      </div>
      <p role="status" className="sr-only">
        {visible && (finished ? 'The demo task is done' : DEMO_STEPS[moment.active].title)}
      </p>
    </div>
  )
}
