// The whole Railway project. Preview with `railway config plan`, then `railway config apply`.
import { defineRailway, preserve, project, redis, service } from 'railway/iac'

export default defineRailway(() => {
  const queue = redis('redis')

  const storage = {
    SUPABASE_URL: 'https://wvruhqncgqiejyoowynf.supabase.co',
    SUPABASE_STORAGE_BUCKET: 'fingo-assets',
  }
  // Only the worker talks to the AI, so only the worker has the key.
  const ai = { AI_PROVIDER: 'gemini' }
  // Previews of generated websites have their own address, so that browsers keep them apart from
  // FINGO. Made once with `railway domain --service worker --port 8100`.
  const appUrl = 'https://fingo-production-d8482b14.up.railway.app'
  const previewHost = 'worker-production-8dc2bc70.up.railway.app'
  const region = { 'europe-west4-drams3a': 1 } // Amsterdam: closest to the database in Ireland.

  // Django plus the built React app. Code is uploaded with `railway up`.
  const app = service('fingo', {
    build: { builder: 'DOCKERFILE', dockerfilePath: 'Dockerfile' },
    preDeploy: 'as-user fingo python manage.py migrate --noinput',
    healthcheck: '/api/v1/health/ready',
    healthcheckTimeout: 120,
    // Sleeps after ten quiet minutes. Awake all month, everything together would cost more than $5.
    deploy: { sleepApplication: true },
    replicas: region,
    env: {
      SECRET_KEY: { generator: '${{secret(64)}}', isSealed: true },
      DATABASE_URL: preserve(), // Set once by hand from backend/.env.supabase.
      REDIS_URL: queue.env.REDIS_URL,
      // Shared connections, closed when unused, because an open one would keep the app awake.
      DB_POOL_IDLE_SECONDS: '15',
      DB_CONN_MAX_AGE: '0', // Django requires this with shared connections.
      ...storage,
      ...ai,
      SUPABASE_SECRET_KEY: preserve(), // Set once by hand from backend/.env.storage.
      EXECUTION_SERVICE_URL: 'http://worker.railway.internal:8100',
      EXECUTION_SERVICE_TOKEN: { generator: '${{secret(64)}}', isSealed: true },
      PREVIEW_URL: `https://${previewHost}`,
    },
  })

  // Background jobs, from the same image. It also sends jobs that Redis lost (`--beat`), so there
  // must be exactly one. It never sleeps, because it keeps asking for work. Two jobs at a time, so
  // that a file check does not wait for a build, which takes a minute or more. The preview service
  // runs beside it as another user, see scripts/start-worker.
  const worker = service('worker', {
    build: { builder: 'DOCKERFILE', dockerfilePath: 'Dockerfile' },
    start: 'start-worker',
    preDeploy: 'as-user fingo python manage.py check_ai',
    healthcheck: '/health/live',
    healthcheckTimeout: 120,
    replicas: region,
    env: {
      SECRET_KEY: { generator: '${{secret(64)}}', isSealed: true },
      DATABASE_URL: app.env.DATABASE_URL,
      REDIS_URL: queue.env.REDIS_URL,
      ...storage,
      ...ai,
      // Best first. The others are for when it is busy, or its 20 free requests a day are used.
      AI_MODEL: 'gemini-3.8-flash,gemini-3.6-flash,gemini-3.5-flash-lite',
      GEMINI_API_KEY: preserve(), // Set once by hand from backend/.env.
      SUPABASE_SECRET_KEY: app.env.SUPABASE_SECRET_KEY,
      EXECUTION_SERVICE_URL: 'http://localhost:8100',
      EXECUTION_SERVICE_TOKEN: app.env.EXECUTION_SERVICE_TOKEN,
      // The preview service gets only these three, and the port.
      PORT: '8100',
      INTERNAL_TOKEN: app.env.EXECUTION_SERVICE_TOKEN,
      APP_ORIGIN: appUrl,
      PUBLIC_HOST: previewHost,
    },
  })

  return project('fingo', { resources: [app, worker, queue] })
})
