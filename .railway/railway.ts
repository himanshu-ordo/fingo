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
  const region = { 'europe-west4-drams3a': 1 } // Amsterdam: closest to the database in Ireland.

  // Django plus the built React app. Code is uploaded with `railway up`.
  const app = service('fingo', {
    build: { builder: 'DOCKERFILE', dockerfilePath: 'Dockerfile' },
    preDeploy: 'python manage.py migrate --noinput',
    healthcheck: '/api/v1/health/ready',
    healthcheckTimeout: 120,
    replicas: region,
    env: {
      SECRET_KEY: { generator: '${{secret(64)}}', isSealed: true },
      DATABASE_URL: preserve(), // Set once by hand from backend/.env.supabase.
      REDIS_URL: queue.env.REDIS_URL,
      DB_CONN_MAX_AGE: '0', // An open connection would stop the free plan from sleeping.
      ...storage,
      ...ai,
      SUPABASE_SECRET_KEY: preserve(), // Set once by hand from backend/.env.storage.
    },
  })

  // Background jobs, from the same image. It also sends jobs that Redis lost (`--beat`), so there
  // must be exactly one. It never sleeps, because it keeps asking for work. Two jobs at a time, so
  // that a file check does not wait for a build, which takes a minute or more.
  const worker = service('worker', {
    build: { builder: 'DOCKERFILE', dockerfilePath: 'Dockerfile' },
    start: 'celery -A config worker --beat --concurrency 2 --loglevel INFO',
    preDeploy: 'python manage.py check_ai',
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
    },
  })

  return project('fingo', { resources: [app, worker, queue] })
})
