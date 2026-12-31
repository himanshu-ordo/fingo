// The whole Railway project. Preview with `railway config plan`, then `railway config apply`.
import { defineRailway, preserve, project, redis, service } from 'railway/iac'

export default defineRailway(() => {
  const queue = redis('redis')

  const storage = {
    SUPABASE_URL: 'https://wvruhqncgqiejyoowynf.supabase.co',
    SUPABASE_STORAGE_BUCKET: 'fingo-assets',
  }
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
      SUPABASE_SECRET_KEY: preserve(), // Set once by hand from backend/.env.storage.
    },
  })

  // Background jobs, from the same image. It also sends jobs that Redis lost (`--beat`), so there
  // must be exactly one. It never sleeps, because it keeps asking for work.
  const worker = service('worker', {
    build: { builder: 'DOCKERFILE', dockerfilePath: 'Dockerfile' },
    start: 'celery -A config worker --beat --concurrency 1 --loglevel INFO',
    replicas: region,
    env: {
      SECRET_KEY: { generator: '${{secret(64)}}', isSealed: true },
      DATABASE_URL: app.env.DATABASE_URL,
      REDIS_URL: queue.env.REDIS_URL,
      ...storage,
      SUPABASE_SECRET_KEY: app.env.SUPABASE_SECRET_KEY,
    },
  })

  return project('fingo', { resources: [app, worker, queue] })
})
