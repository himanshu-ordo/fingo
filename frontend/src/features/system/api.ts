import { ApiError, request } from '../../lib/api'

export type ComponentStatus = 'ok' | 'error'

export interface SystemStatus {
  status: 'ok' | 'degraded'
  components: Record<'database' | 'redis' | 'execution', ComponentStatus>
}

export interface Heartbeat {
  id: string
  status: 'pending' | 'running' | 'succeeded' | 'failed'
  result: { worker: string; completed_at: string } | null
}

export const getSystemStatus = (signal?: AbortSignal) =>
  request<SystemStatus>({ url: '/system/status', signal })

const createHeartbeat = () => request<Heartbeat>({ method: 'POST', url: '/system/heartbeats' })

const getHeartbeat = (id: string) => request<Heartbeat>({ url: `/system/heartbeats/${id}` })

const POLL_MS = 400
const DEADLINE_MS = 15_000

/** Queues a heartbeat and waits for a worker to finish it. */
export async function runHeartbeat(): Promise<Heartbeat> {
  let heartbeat = await createHeartbeat()
  const deadline = Date.now() + DEADLINE_MS
  while (heartbeat.status === 'pending' || heartbeat.status === 'running') {
    if (Date.now() > deadline) {
      throw new ApiError('timeout', 'No worker picked up the job within 15 seconds.')
    }
    await new Promise((resolve) => setTimeout(resolve, POLL_MS))
    heartbeat = await getHeartbeat(heartbeat.id)
  }
  if (heartbeat.status === 'failed') throw new ApiError('task_failed', 'The worker could not finish the job.')
  return heartbeat
}
