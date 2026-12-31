import { ApiError, request } from '../../lib/api'

export interface Progress {
  stage: string
  line: string
  /** How long each finished stage took. */
  seconds: Record<string, number>
}

export interface Job<Result> {
  id: string
  status: 'queued' | 'running' | 'succeeded' | 'failed'
  /** Only some kinds of job say what they are doing. */
  progress?: Progress | null
  result: Result | null
  error: { code: string; message: string } | null
}

const FIRST_PAUSE_MS = 400
const LONGEST_PAUSE_MS = 2_000

/** Asks again and again, less and less often, until the job is done. Rejects if it failed. */
export async function waitForJob<Result>(
  job: Job<Result>,
  signal: AbortSignal,
  onNews?: (job: Job<Result>) => void,
): Promise<Result> {
  let pause = FIRST_PAUSE_MS
  while (job.status === 'queued' || job.status === 'running') {
    await new Promise((resolve) => setTimeout(resolve, pause))
    signal.throwIfAborted()
    pause = Math.min(pause * 1.4, LONGEST_PAUSE_MS)
    try {
      job = await request<Job<Result>>({ url: `/jobs/${job.id}`, signal })
      onNews?.(job)
    } catch (cause) {
      // The job goes on without us, so a short loss of connection does not matter.
      if (!(cause instanceof ApiError) || (cause.status !== null && cause.status < 500)) throw cause
    }
  }
  if (job.status === 'failed') {
    throw new ApiError(job.error?.code ?? 'failed', job.error?.message ?? 'Something went wrong.')
  }
  return job.result as Result
}
