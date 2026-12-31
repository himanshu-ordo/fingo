import { useEffect, useRef, useState } from 'react'
import { Button, Problem } from '../../components/ui'
import { ApiError, request, toFormErrors } from '../../lib/api'
import { waitForJob, type Job } from '../jobs/api'

interface CheckResult {
  files: number
  problems: { path: string | null; line: number | null; message: string }[]
}

const SLOW_MS = 15_000

export function CheckFiles({ projectId }: { projectId: string }) {
  const [state, setState] = useState<'idle' | 'checking' | 'slow'>('idle')
  const [result, setResult] = useState<CheckResult | null>(null)
  const [error, setError] = useState<string | null>(null)
  // Kept until the API has answered, so that a second try after a lost reply starts no second job.
  const key = useRef<string | null>(null)
  const abort = useRef<AbortController | null>(null)
  useEffect(() => () => abort.current?.abort(), [])

  const check = async () => {
    abort.current = new AbortController()
    const { signal } = abort.current
    key.current ??= crypto.randomUUID()
    setState('checking')
    setError(null)
    setResult(null)
    const timer = setTimeout(() => setState('slow'), SLOW_MS)
    try {
      const job = await request<Job<CheckResult>>({
        method: 'POST',
        url: `/projects/${projectId}/checks`,
        headers: { 'Idempotency-Key': key.current },
      })
      key.current = null
      setResult(await waitForJob(job, signal))
    } catch (cause) {
      if (signal.aborted) return
      if (cause instanceof ApiError && cause.status !== null) key.current = null
      setError(toFormErrors(cause).form)
    } finally {
      clearTimeout(timer)
    }
    setState('idle')
  }

  const count = result?.problems.length ?? 0
  return (
    <section aria-labelledby="check" className="panel mt-6 p-5 sm:px-8 sm:py-6">
      <div className="flex flex-wrap items-center justify-between gap-4">
        <div>
          <h2 id="check" className="font-display text-3xl font-medium">
            Check the saved files
          </h2>
          <p className="mt-1">Finds missing files, broken links and invalid JSON.</p>
        </div>
        <Button disabled={state !== 'idle'} onClick={() => void check()}>
          {state === 'idle' ? 'Check files' : 'Checking…'}
        </Button>
      </div>
      <div role="status" className="not-empty:mt-5">
        {state === 'slow' && <p>This takes longer than usual. It goes on in the background.</p>}
        {result && (
          <p className="font-medium">
            {count === 0
              ? `No problems found in ${result.files} ${result.files === 1 ? 'file' : 'files'}.`
              : `${count === 1 ? '1 problem' : `${count} problems`} found.`}
          </p>
        )}
      </div>
      {error && (
        <div className="mt-5">
          <Problem>{error}</Problem>
        </div>
      )}
      {result && count > 0 && (
        <ul className="mt-3 grid gap-2">
          {result.problems.map((problem, index) => (
            <li key={index} className="wrap-anywhere">
              {problem.path && (
                <span className="font-mono text-sm">
                  {problem.path}
                  {problem.line && `, line ${problem.line}`}:{' '}
                </span>
              )}
              {problem.message}
            </li>
          ))}
        </ul>
      )}
    </section>
  )
}
