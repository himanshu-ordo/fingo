import { useCallback, useEffect, useRef, useState } from 'react'
import { ApiError, toFormErrors } from '../../lib/api'
import { waitForJob, type Job } from '../jobs/api'
import { getBuilder, startBuild, type Builder, type Built } from './api'

/** Builds the website of a project. Finds a build that is already running, also after a reload. */
export function useBuild(projectId: string) {
  const [builder, setBuilder] = useState<Builder | null>(null)
  const [job, setJob] = useState<Job<Built> | null>(null)
  const [starting, setStarting] = useState(false)
  const [built, setBuilt] = useState<Built | null>(null)
  const [error, setError] = useState<string | null>(null)
  // Kept until the API has answered, so that a second try after a lost reply starts no second build.
  const key = useRef<string | null>(null)
  const abort = useRef<AbortController | null>(null)

  const follow = useCallback(async (next: Job<Built>, signal: AbortSignal) => {
    setJob(next)
    try {
      setBuilt(await waitForJob(next, signal, setJob))
    } catch (cause) {
      if (signal.aborted) return
      setError(toFormErrors(cause).form)
    }
    setJob(null)
  }, [])

  useEffect(() => {
    const controller = new AbortController()
    const { signal } = controller
    abort.current = controller
    getBuilder(projectId).then(
      (found) => {
        if (signal.aborted) return
        setBuilder(found)
        const [latest] = found.recent
        if (latest?.status === 'queued' || latest?.status === 'running') void follow(latest, signal)
        else if (latest?.status === 'failed') setError(latest.error?.message ?? null)
      },
      (cause: unknown) => {
        if (!signal.aborted) setError(toFormErrors(cause).form)
      },
    )
    return () => controller.abort()
  }, [projectId, follow])

  const start = async () => {
    const signal = abort.current?.signal
    if (!signal || starting || job) return
    key.current ??= crypto.randomUUID()
    setStarting(true)
    setError(null)
    try {
      const next = await startBuild(projectId, key.current)
      key.current = null
      if (!signal.aborted) void follow(next, signal)
    } catch (cause) {
      if (cause instanceof ApiError && cause.status !== null) key.current = null
      if (!signal.aborted) {
        const limit = cause instanceof ApiError && cause.code === 'throttled'
        setError(limit ? 'You have used all your builds for today. Try again tomorrow.' : toFormErrors(cause).form)
      }
    }
    setStarting(false)
  }

  return { builder, job, starting, built, error, start }
}
