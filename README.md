# FINGO

Give it a goal. FINGO gets it done.

An agent that builds a website from a description. V1 produces plain HTML, CSS and JavaScript projects.

**Status:** Phases 1 to 5 of 10 are done: setup, accounts and projects, project files, background jobs, and AI generation. FINGO can build a new website, but it cannot change an existing one, preview it, test it in a browser or pack it as a ZIP yet.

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
| `make e2e` | Browser test through every service (needs `AI_PROVIDER=mock make dev` running, and `make storage` once) |
| `make lint` | Ruff, oxlint and the TypeScript compiler |
| `make gemini` | Check a Gemini API key and switch local work from sample pages to the real AI |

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
| `GET`, `POST /api/v1/projects/{id}/generations` | List the latest builds, or let the AI build the website. `POST` answers 202 with a job, and 409 if the project already has text files |
| `GET /api/v1/jobs/{id}` | Status, progress, result or error of a job you started |
| `GET /api/v1/system/status` | Also checks the execution service |
| `POST /api/v1/system/heartbeats` | Queue a test job for the worker |
| `GET /api/v1/system/heartbeats/{id}` | Result of that job |

The `/system` endpoints need no sign-in, so they return 404 unless `ENABLE_DIAGNOSTICS` is on. It follows `DEBUG` by default.

Someone else's project answers 404, the same as one that does not exist. `POST`, `DELETE` and other changes need the `X-CSRFToken` header. Sign-up, login, project creation and builds are rate limited.

## AI

A build is one background job in [backend/apps/ai/generate.py](backend/apps/ai/generate.py):

1. `PromptBuilder` turns the goal and the list of uploaded files into a prompt.
2. The provider streams back JSON with a summary, a plan and files. The project page shows what is being written.
3. `read_site` refuses the whole answer if anything in it is unsafe or incomplete: paths, file types, sizes, a missing `index.html`, a page or stylesheet that stops halfway. Then the same check as "Check files" looks for broken links.
4. If something is wrong, the AI gets one chance to repair it.
5. All files are saved in one transaction, or none are. Generated code is only stored here, never run.

| Setting | Meaning |
| --- | --- |
| `AI_PROVIDER` | `gemini`, `mock` (sample pages, free and offline) or empty (building is off) |
| `AI_MODEL` | One or more models, best first. When one is busy or used up, the next one is asked |
| `GEMINI_API_KEY` | Only the worker needs it. Get one at <https://aistudio.google.com/apikey> |

To add another provider, write a subclass of `AIProvider` in `backend/apps/ai/providers/` and add it to the list in `__init__.py`. `python manage.py check_ai` tests the key and models without using any quota, and runs before each worker deploy.

Google's rules for its **free** Gemini tier:

- Google may use prompts and answers to improve its products, and people may read them. The project page says so.
- Apps offered to users in the European Economic Area, Switzerland or the United Kingdom must use the **paid** tier.
- Users must be 18 or older.
- All users share one daily limit for each model. FINGO also allows each user 10 builds a day.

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

- The Free plan allows three services and $5 of usage a month. FINGO uses all three: the app, the Celery worker and Redis. The worker needs 220 to 260 MB of memory and never sleeps, which costs roughly $2.50 of the $5.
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
- **AI answers are untrusted input.** Real answers have been valid JSON marked as finished with a page that stopped in the middle of a tag, so completeness is checked and not assumed.
- **The sea is one WebGL shader** in `frontend/src/features/ocean/`, shared by the landing page and, slightly blurred, the background of every other page. It has no animation library and no video. It stops when the tab is hidden, lowers its resolution on slow devices, stays still for people who prefer reduced motion, and is replaced by a plain background without WebGL or a graphics chip.
- **Django 5.2 LTS** rather than 6.1, for its longer support window.
