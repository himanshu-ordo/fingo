import { useCallback, useEffect, useState } from 'react'
import { Link } from 'react-router'
import { getSystemStatus, runHeartbeat, type SystemStatus } from '../features/system/api'
import { ApiError, toApiError } from '../lib/api'

type State = 'checking' | 'ok' | 'error' | 'unknown'

const LABELS: Record<State, string> = {
  checking: 'Checking',
  ok: 'Working',
  error: 'Not responding',
  unknown: 'Unknown',
}

const DOTS: Record<State, string> = {
  checking: 'bg-line',
  ok: 'bg-turquoise',
  error: 'bg-coral-deep',
  unknown: 'bg-line',
}

function Row({ name, detail, state }: { name: string; detail: string; state: State }) {
  return (
    <li className="flex items-center justify-between gap-6 border-t border-line py-4">
      <div>
        <p className="font-medium">{name}</p>
        <p className="text-sm text-ink-soft">{detail}</p>
      </div>
      <p className="flex shrink-0 items-center gap-2 text-sm">
        <span aria-hidden className={`size-2.5 rounded-full ${DOTS[state]}`} />
        {LABELS[state]}
      </p>
    </li>
  )
}

const messageOf = (error: unknown) =>
  (error instanceof ApiError ? error : toApiError(error)).message

const WORKER_DETAIL = 'Runs background jobs'

const runChecks = () => Promise.allSettled([getSystemStatus(), runHeartbeat()])
type Checks = Awaited<ReturnType<typeof runChecks>>

export function SystemStatusPage() {
  const [checking, setChecking] = useState(true)
  const [status, setStatus] = useState<SystemStatus | null>(null)
  const [worker, setWorker] = useState<{ state: State; detail: string }>({
    state: 'checking',
    detail: WORKER_DETAIL,
  })
  const [error, setError] = useState<string | null>(null)

  const show = useCallback(([system, heartbeat]: Checks) => {
    const apiAnswered = system.status === 'fulfilled'
    setStatus(apiAnswered ? system.value : null)
    setError(apiAnswered ? null : messageOf(system.reason))
    if (heartbeat.status === 'fulfilled') {
      setWorker({ state: 'ok', detail: `Job finished by ${heartbeat.value.result?.worker}` })
    } else if (apiAnswered) {
      setWorker({ state: 'error', detail: messageOf(heartbeat.reason) })
    } else {
      setWorker({ state: 'unknown', detail: WORKER_DETAIL })
    }
    setChecking(false)
  }, [])

  useEffect(() => {
    let current = true
    void runChecks().then((checks) => {
      if (current) show(checks)
    })
    return () => {
      current = false
    }
  }, [show])

  const recheck = () => {
    setChecking(true)
    void runChecks().then(show)
  }

  const stateOf = (name: keyof SystemStatus['components']): State =>
    checking ? 'checking' : (status?.components[name] ?? 'unknown')

  return (
    <main className="mx-auto max-w-xl px-6 py-16">
      <Link to="/" className="font-display text-2xl">
        FINGO
      </Link>
      <h1 className="mt-10 font-display text-5xl">System status</h1>
      {error && (
        <p role="alert" className="mt-4 text-coral-deep">
          {error}
        </p>
      )}
      <ul className="mt-8 border-b border-line" aria-busy={checking}>
        <Row
          name="API"
          detail="Django"
          state={checking ? 'checking' : status ? 'ok' : 'error'}
        />
        <Row name="Database" detail="PostgreSQL" state={stateOf('database')} />
        <Row name="Queue" detail="Redis" state={stateOf('redis')} />
        <Row
          name="Worker"
          detail={checking ? WORKER_DETAIL : worker.detail}
          state={checking ? 'checking' : worker.state}
        />
        <Row name="Execution service" detail="FastAPI, internal" state={stateOf('execution')} />
      </ul>
      <button
        type="button"
        onClick={recheck}
        disabled={checking}
        className="mt-8 cursor-pointer rounded-full bg-teal px-5 py-2.5 text-sm font-medium text-white transition-colors hover:bg-ink disabled:cursor-default disabled:opacity-60"
      >
        {checking ? 'Checking…' : 'Check again'}
      </button>
    </main>
  )
}
