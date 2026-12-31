# FINGO

Give it a goal. FINGO gets it done.

An agent that plans, writes, previews and tests a website from a description. V1 produces plain HTML, CSS and JavaScript projects.

**Status:** Phases 1 to 4 of 10 are done: setup, accounts and projects, project files, and background jobs. The landing page is finished. AI generation is not built yet.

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
| `make e2e` | Browser test through every service (needs `make dev` running, and `make storage` once) |
| `make lint` | Ruff, oxlint and the TypeScript compiler |
| `make gemini` | Check a Gemini API key and save it to `backend/.env` (used from Phase 5) |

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
| `GET /api/v1/health/ready` | Database and Redis answer. 503 if not. Used as the deploy health check |
| `GET /api/v1/auth/session` | Who is signed in. Also sets the CSRF cookie |
| `POST /api/v1/auth/register`, `login`, `logout` | Accounts, using session cookies |
| `GET`, `POST /api/v1/projects` | List your projects (`?page=`), or create one |
| `GET`, `DELETE /api/v1/projects/{id}` | View or delete one of your projects |
| `GET`, `POST /api/v1/projects/{id}/files` | List the files, or create a text file |
| `POST /api/v1/projects/{id}/files/upload` | Upload a file as form data: `path` and `file` |
| `GET`, `PATCH`, `DELETE /api/v1/projects/{id}/files/{file_id}` | Read, change or delete a file. A `PATCH` sends the `version` it is based on and gets 409 if there is a newer one |
| `POST /api/v1/projects/{id}/checks` | Start a background check of the files. Answers 202 with a job |
| `GET /api/v1/jobs/{id}` | Status, result or error of a job you started |
| `GET /api/v1/system/status` | Also checks the execution service |
| `POST /api/v1/system/heartbeats` | Queue a test job for the worker |
| `GET /api/v1/system/heartbeats/{id}` | Result of that job |

The `/system` endpoints need no sign-in, so they return 404 unless `ENABLE_DIAGNOSTICS` is on. It follows `DEBUG` by default.

Someone else's project answers 404, the same as one that does not exist. `POST`, `DELETE` and other changes need the `X-CSRFToken` header. Sign-up, login and project creation are rate limited.

## Supabase

```sh
make supabase
```

This asks for the database password, connects through the session pooler, runs the migrations and saves the connection string to `backend/.env.supabase` (ignored by Git). It also removes the access that Supabase's public API roles get by default, so the public key cannot read FINGO's tables. As a second safeguard, turn off the Data API in the Supabase dashboard; FINGO does not use it.

Local development and tests keep using the Postgres in `docker-compose.yml`, so they never touch production data.

```sh
make storage
```

This asks for a Supabase **secret key** (`sb_secret_…`) and creates two private buckets: `fingo-assets` for production and `fingo-assets-dev` for local work and the browser tests. Images, videos and fonts go there, and browsers get links that work for ten minutes. Text files are stored in Postgres. Which files are allowed, and how large they may be, is in [backend/apps/projects/paths.py](backend/apps/projects/paths.py).

## Deployment

FINGO runs on [Railway](https://railway.com), whose Free plan needs no payment card. The [Dockerfile](Dockerfile) packages Django with the built React app, and [.railway/railway.ts](.railway/railway.ts) describes the services, migrations and health check.

```sh
npm --prefix .railway ci
railway config plan          # preview changes to services or settings
railway up --service fingo   # deploy the site, and migrate the database
railway up --service worker  # deploy the same code to the background worker
```

Live at <https://fingo-production-d8482b14.up.railway.app>. Pushing to GitHub does not deploy.

- The Free plan allows three services and $5 of usage a month. FINGO uses all three: the app, the Celery worker and Redis. The worker needs about 160 MB of memory and never sleeps, which costs roughly $1.70 of the $5.
- The execution service (Phase 7) would be a fourth service, so it needs another place.
- When the monthly usage runs out, Railway stops the services until the next month. It cannot charge without a card.

## Design decisions

- **One origin for the browser.** Vite proxies `/api` to Django, and in production Django serves the built app itself. Session cookies stay first-party and no CORS rules are needed.
- **The user model came first.** Django cannot easily change it after the first migration, so sign-in by email and UUID keys were set up in Phase 1.
- **The execution service gets no secrets.** It has its own `.env` with only a shared token, because it will sit closest to untrusted generated code.
- **Closed by default.** API endpoints require sign-in unless they opt out. Missing secrets stop startup.
- **Background work is a row in Postgres first.** `enqueue()` in `apps/jobs/service.py` saves the job in the same transaction as the change that needs it, and Celery only gets its ID. Every 15 seconds a relay sends what was not sent, retries what failed for a moment, and rescues jobs whose worker died. Redis can lose everything without losing work.
- **Jobs can run twice, but count once.** A worker claims a job in one statement, a late worker cannot overwrite a newer attempt, and clients can send an `Idempotency-Key` so that a repeated request does not start a second job.
- **One correlation ID** follows a request into its jobs and every log line. It is in the `X-Correlation-ID` header of every response.
- **The sea is one WebGL shader** in `frontend/src/features/ocean/`, shared by the landing page and, slightly blurred, the background of every other page. It has no animation library and no video. It stops when the tab is hidden, lowers its resolution on slow devices, stays still for people who prefer reduced motion, and is replaced by a plain background without WebGL or a graphics chip.
- **Django 5.2 LTS** rather than 6.1, for its longer support window.
