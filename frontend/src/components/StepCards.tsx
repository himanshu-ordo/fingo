import type { CSSProperties } from 'react'
import { formatSeconds, HEADER, OPEN } from './step-cards'
import './step-cards.css'

const DOTS = 32

interface Props {
  steps: { title: string; seconds?: number }[]
  /** The step being worked on. */
  active: number
  /** Time spent on that step so far. */
  seconds: number
  /** From 0 to 1, or left out when nobody can know. */
  progress?: number
  line: string
}

/** Finished steps are piled up behind the active one. The rest wait below it. */
export function StepCards({ steps, active, seconds, progress, line }: Props) {
  return (
    <ol className="relative">
      {steps.map((step, index) => {
        const behind = Math.max(active - index, 0)
        const state = behind ? 'finished' : index === active ? 'active' : 'waiting'
        const top =
          state === 'waiting' ? active * HEADER + OPEN + 12 + (index - active - 1) * (HEADER + 8) : index * HEADER
        const style: CSSProperties = {
          transform: `translateY(${top}px) scale(${1 - Math.min(behind, 4) * 0.035})`,
          height: state === 'waiting' ? HEADER : state === 'active' ? OPEN : HEADER + 40,
          zIndex: index,
        }
        return (
          <li
            key={step.title}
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
                {state === 'finished' && step.seconds !== undefined && formatSeconds(step.seconds)}
                {state === 'active' && formatSeconds(seconds)}
                {state === 'waiting' && <span className="sr-only">Waiting</span>}
              </span>
            </div>
            {state === 'active' && (
              <div className="grid gap-4 pt-2">
                <DottedWave progress={progress} />
                <p className="truncate font-mono text-sm">{line}</p>
              </div>
            )}
          </li>
        )
      })}
    </ol>
  )
}

function DottedWave({ progress }: { progress?: number }) {
  return (
    <div
      role="progressbar"
      aria-label="Step progress"
      aria-valuemin={0}
      aria-valuemax={100}
      aria-valuenow={progress === undefined ? undefined : Math.round(progress * 100)}
      className="flex h-7 items-center justify-between"
    >
      {Array.from({ length: DOTS }, (_, i) => (
        <span
          key={i}
          style={{ animationDelay: `${i * -0.11}s` }}
          className={`dot-wave size-1.5 rounded-full transition-colors duration-300 ${
            progress === undefined || i / DOTS <= progress ? 'bg-lime' : 'bg-white/30'
          }`}
        />
      ))}
    </div>
  )
}
