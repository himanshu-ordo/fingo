// The whole Railway project. Preview with `railway config plan`, then `railway config apply`.
import { defineRailway, preserve, project, redis, service } from 'railway/iac'

export default defineRailway(() => {
  const queue = redis('redis')

  // Django plus the built React app. Code is uploaded with `railway up`.
  const app = service('fingo', {
    build: { builder: 'DOCKERFILE', dockerfilePath: 'Dockerfile' },
    preDeploy: 'python manage.py migrate --noinput',
    healthcheck: '/api/v1/health/ready',
    healthcheckTimeout: 120,
    replicas: { 'europe-west4-drams3a': 1 }, // Amsterdam: closest to the database in Ireland.
    env: {
      SECRET_KEY: { generator: '${{secret(64)}}', isSealed: true },
      DATABASE_URL: preserve(), // Set once by hand from backend/.env.supabase.
      REDIS_URL: queue.env.REDIS_URL,
      DB_CONN_MAX_AGE: '0', // An open connection would stop the free plan from sleeping.
    },
  })

  return project('fingo', { resources: [app, queue] })
})
