import { useCallback, useEffect, useRef, useState } from 'react'
import { ApiError, toFormErrors } from '../../lib/api'
import type { ProjectFile } from '../files/api'
import { waitForJob } from '../jobs/api'
import { getTesting, startTest, type Report, type TestJob, type Testing } from './api'

/** Tests a website, and shows the latest report. Finds a test that is already running, also after a reload. */
export function useTesting(projectId: string, files: ProjectFile[]) {
  const [enabled, setEnabled] = useState(false)
  const [found, setFound] = useState<{ report: Report; contents: string } | null>(null)
  const [job, setJob] = useState<TestJob | null>(null)
  const [starting, setStarting] = useState(false)
  const [error, setError] = useState<string | null>(null)
  // Kept until the API has answered, so that a second try after a lost reply starts no second test.
  const key = useRef<string | null>(null)
  const abort = useRef<AbortController | null>(null)

  const contents = files.map((file) => `${file.id} ${file.version}`).join()
  const now = useRef(contents)
  useEffect(() => {
    now.current = contents
  }, [contents])

  const show = useCallback((testing: Testing, seen: string) => {
    setEnabled(testing.enabled)
    setFound(testing.report && { report: testing.report, contents: seen })
  }, [])

  const follow = useCallback(
    async (next: TestJob, signal: AbortSignal) => {
      setJob(next)
      try {
        await waitForJob(next, signal, setJob)
        const seen = now.current
        const testing = await getTesting(projectId)
        if (!signal.aborted) show(testing, seen)
      } catch (cause) {
        if (signal.aborted) return
        setError(toFormErrors(cause).form)
      }
      setJob(null)
    },
    [projectId, show],
  )

  useEffect(() => {
    const controller = new AbortController()
    const { signal } = controller
    abort.current = controller
    const seen = now.current
    getTesting(projectId).then(
      (testing) => {
        if (signal.aborted) return
        show(testing, seen)
        const { latest } = testing
        if (latest?.status === 'queued' || latest?.status === 'running') void follow(latest, signal)
        else if (latest?.status === 'failed') setError(latest.error?.message ?? null)
      },
      (cause: unknown) => {
        if (!signal.aborted) setError(toFormErrors(cause).form)
      },
    )
    return () => controller.abort()
  }, [projectId, show, follow])

  const start = async () => {
    const signal = abort.current?.signal
    if (!signal || starting || job) return
    key.current ??= crypto.randomUUID()
    setStarting(true)
    setError(null)
    try {
      const next = await startTest(projectId, key.current)
      key.current = null
      if (!signal.aborted) void follow(next, signal)
    } catch (cause) {
      if (cause instanceof ApiError && cause.status !== null) key.current = null
      if (!signal.aborted) setError(toFormErrors(cause).form)
    }
    setStarting(false)
  }

  return {
    enabled,
    report: found?.report ?? null,
    outdated: found !== null && (found.report.outdated || found.contents !== contents),
    job,
    starting,
    error,
    start,
  }
}
