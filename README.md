# FINGO

Give it a goal. FINGO gets it done.

An agent that plans, writes, previews and tests a website from a description. V1 produces plain HTML, CSS and JavaScript projects.

**Status:** Phase 1 of 10 (project setup) is done. There is no sign-in, AI generation or landing page yet.

## Run it locally

You need Node 22+, Python 3.13, [uv](https://docs.astral.sh/uv/) and Docker.

```sh
make setup   # install dependencies, create .env files with fresh secrets
make dev     # start Postgres and Redis, migrate, run all four processes
```

Open <http://localhost:5173/status>. All five rows should say "Working".

| Command | What it does |
| --- | --- |
| `make test` | Unit tests for all three codebases |
| `make test-integration` | A real Celery worker against real Redis and Postgres |
| `make e2e` | Browser test through every service (needs `make dev` running) |
| `make lint` | Ruff, oxlint and the TypeScript compiler |

## Layout

| Folder | Service | Owns |
| --- | --- | --- |
| `frontend/` | React, Vite, TypeScript, Tailwind | Everything the user sees |
| `backend/` | Django, DRF and the Celery worker | All business logic and all stored data |
| `execution/` | FastAPI, internal only | Sandboxes and previews (from Phase 7). Stores nothing |

```
Browser ── /api ──> Django ──> PostgreSQL (Supabase)
                      │  └───> FastAPI execution service
                      └─ Redis ──> Celery worker ──> PostgreSQL
```

## API

Successful responses are `{"data": ...}`. Failures are `{"error": {"code", "message", "details"}}`.

| Endpoint | Purpose |
| --- | --- |
| `GET /api/v1/health/live` | The process is up |
| `GET /api/v1/health/ready` | Database and Redis answer. 503 if not. Use this as the Render health check |
| `GET /api/v1/system/status` | Also checks the execution service |
| `POST /api/v1/system/heartbeats` | Queue a test job for the worker |
| `GET /api/v1/system/heartbeats/{id}` | Result of that job |

The `/system` endpoints need no sign-in, so they return 404 unless `ENABLE_DIAGNOSTICS` is on. It follows `DEBUG` by default.

## Supabase

```sh
make supabase
```

This asks for the database password, connects through the session pooler, runs the migrations and saves the connection string to `backend/.env.supabase` (ignored by Git). It also removes the access that Supabase's public API roles get by default, so the public key cannot read FINGO's tables. As a second safeguard, turn off the Data API in the Supabase dashboard; FINGO does not use it.

Local development and tests keep using the Postgres in `docker-compose.yml`, so they never touch production data.

## Deploying to Render

[render.yaml](render.yaml) describes the three free services: frontend, API and Redis. In Render, choose **New > Blueprint**, pick this repository and paste the Supabase connection string when asked for `DATABASE_URL`. The other secrets are generated.

- The Celery worker and the execution service need a paid plan, so they are not deployed until a phase uses them (4 and 7). Background jobs do not run on Render before then.
- The free API sleeps after 15 minutes without traffic and takes about a minute to wake.
- If Render changes a service's address because the name is taken, update the two `onrender.com` addresses in `render.yaml`.

## Design decisions

- **One origin for the browser.** Vite proxies `/api` to Django, and a Render rewrite rule will do the same in production. Session cookies stay first-party and no CORS rules are needed.
- **The user model came first.** Django cannot easily change it after the first migration, so sign-in by email and UUID keys were set up in Phase 1.
- **The execution service gets no secrets.** It has its own `.env` with only a shared token, because it will sit closest to untrusted generated code.
- **Closed by default.** API endpoints require sign-in unless they opt out. Missing secrets stop startup.
- **All jobs are queued through `apps/core/dispatch.py`,** which turns a Redis outage into a quick 503.
- **Django 5.2 LTS** rather than 6.1, for its longer support window.
