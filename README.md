# FINGO

Give it a goal. FINGO gets it done.

An agent that builds and changes a website from a description. V1 produces plain HTML, CSS and JavaScript projects.

**Status:** All ten phases are done. FINGO can build a website, change it, show it, test it and pack it. [What V1 does not have](#what-v1-does-not-have) is at the end.

## Run it locally

You need Node 22+, Python 3.13, [uv](https://docs.astral.sh/uv/) and Docker.

```sh
make setup   # install dependencies, create .env files with fresh secrets
make dev     # start Postgres and Redis, migrate, run all five processes
```

Open <http://localhost:5173/status>. All five rows should say "Working".

| Command | What it does |
| --- | --- |
| `make test` | Unit tests for all three codebases |
| `make test-integration` | A real Celery worker against real Redis and Postgres |
| `make e2e` | Browser test through every service (needs `AI_PROVIDER=mock make dev` running, and `make storage` once) |
| `make rehearsal` | Builds the production image, runs it with production settings and repeats the browser tests against it |
| `make backup` | Saves the production database to `backups/` on this machine |
| `make lint` | Ruff, oxlint and the TypeScript compiler |
| `make gemini` | Check a Gemini API key and switch local work from sample pages to the real AI |

## Layout

| Folder | Service | Owns |
| --- | --- | --- |
| `frontend/` | React, Vite, TypeScript, Tailwind | Everything the user sees |
| `backend/` | Django, DRF and the Celery worker | All business logic and all stored data |
| `execution/` | FastAPI, on its own address, and the test browser | Previews and tests of generated websites, in memory only |

```
Browser ── /api ──> Django ──> PostgreSQL (Supabase)
                      │  └───> FastAPI execution service <── /p/{token}/ ── preview frame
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
| `GET`, `POST /api/v1/projects/{id}/generations` | List the latest work of the AI, or start some. An empty `POST` builds a new website. With an `instruction` it changes the one there is. Answers 202 with a job |
| `GET`, `POST /api/v1/projects/{id}/snapshots` | List the versions, or save the files as one |
| `GET`, `DELETE /api/v1/projects/{id}/snapshots/{snapshot_id}` | See what going back to a version would change, or delete it |
| `POST /api/v1/projects/{id}/snapshots/{snapshot_id}/restore` | Go back to a version |
| `POST /api/v1/projects/{id}/preview` | Start the preview, or update it. Answers with its address |
| `GET`, `POST /api/v1/projects/{id}/tests` | The latest test and report, or start a test. Answers 202 with a job |
| `POST /api/v1/projects/{id}/exports` | Pack the files as a ZIP. Answers 202 with a job, which is done already if nothing changed |
| `GET /api/v1/projects/{id}/exports/{export_id}/link` | A download link that works for one minute |
| `GET /api/v1/jobs/{id}` | Status, progress, result or error of a job you started |
| `GET /api/v1/system/status` | Also checks the execution service |
| `POST /api/v1/system/heartbeats` | Queue a test job for the worker |
| `GET /api/v1/system/heartbeats/{id}` | Result of that job |

The `/system` endpoints need no sign-in, so they return 404 unless `ENABLE_DIAGNOSTICS` is on. It follows `DEBUG` by default.

Someone else's project answers 404, the same as one that does not exist. `POST`, `DELETE` and other changes need the `X-CSRFToken` header. A request that the database cannot answer gets 503.

## AI

Building and changing a website are background jobs in [backend/apps/ai/generate.py](backend/apps/ai/generate.py):

1. `PromptBuilder` turns the goal and the list of uploaded files into a prompt. For a change, it adds the request and the text of all files (150,000 characters at most).
2. The provider streams back JSON with a summary, a plan and files. For a change, these are only the files that are new or different. The project page shows what is being written.
3. `read_site` or `read_change` refuses the whole answer if anything in it is unsafe or incomplete: paths, file types, sizes, a missing `index.html`, a page or stylesheet that stops halfway, or a comment such as "rest of the styles stay the same" in place of code. Then the same check as in a test looks for broken links.
4. If something is wrong, the AI gets one chance to repair it.
5. All files are saved in one transaction, together with a version from before and one from after, or nothing is saved. If someone changed one of these files in the meantime, their work stays and the AI's is dropped. Generated code is only stored here, never run.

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
- All users share 20 requests a day for each model (seen in December 2026). A build or change takes one or two. FINGO also allows each user 10 a day.

## Versions

The files that people edit are the working copy. A version is an unchangeable copy of all files, in [backend/apps/projects/snapshots.py](backend/apps/projects/snapshots.py). FINGO makes one when the user asks for it, after it built or changed something, and before anything that replaces files, so there is always a way back.

- Files that stay the same share their text between versions, and images are not copied. An image leaves storage when neither the project nor any version has it.
- Going back changes only the files that differ. An editor that still has an older text open gets a conflict, not a silent overwrite.
- A project keeps 30 versions, or 20 MB of text. The oldest automatic ones go first, and those that the user saved go last.

## Preview

The project page shows the website in a frame and loads it again after every change. Django sends the files to the execution service, which serves them at `/p/{token}/` on its own address. FINGO's servers never run generated code. Only the visitor's browser does, locked in like this:

- **Another website.** The preview has a different address than FINGO, and `PREVIEW_URL` must keep it that way. Locally that is `127.0.0.1` for the preview and `localhost` for FINGO.
- **No identity.** The frame and the `Content-Security-Policy: sandbox` header take away the page's origin, also in a tab of its own. It cannot use FINGO's cookies or API, or read another preview. Only FINGO may put it in a frame, and forms cannot send anything.
- **A secret address for a short time.** The token cannot be guessed, but whoever has the link can see the website. A preview ends after 30 minutes without use, two hours after its last update, or when the project is deleted. The project page starts a new one by itself.

[execution/app/static/frame.js](execution/app/static/frame.js) runs before the website's own scripts. It replaces `localStorage`, which a page without an identity does not have, with one that lasts until the preview is closed. It also reports script errors and missing files to the project page. Links that start with `/` are rewritten to stay inside the preview.

| Setting | Where | Meaning |
| --- | --- | --- |
| `EXECUTION_SERVICE_URL`, `EXECUTION_SERVICE_TOKEN` | Django, worker | Where the service is, and the shared token |
| `PREVIEW_URL` | Django | The address that browsers use for previews |
| `INTERNAL_TOKEN` | Execution service | The same token |
| `APP_ORIGIN` | Execution service | FINGO's address, the only one that may show previews in a frame |
| `PUBLIC_HOST` | Execution service | The public host name. `/internal/` does not exist there |

## Tests

"Test my website" is a background job in [backend/apps/testing/pipeline.py](backend/apps/testing/pipeline.py):

1. It reads the files and looks for missing files, broken links and invalid JSON.
2. The execution service makes a private copy of the website, under an address that only the test browser gets. The user's own preview is not touched.
3. Playwright opens up to six pages in Chromium, each as on a computer and as on a phone. It scrolls, takes a picture, fills in the forms and presses up to twelve buttons for each.
4. It reports pages that are empty, stuck or too wide for a phone, files that do not load, mistakes in scripts with their file and line, and links to places that do not exist. A button that seems to do nothing is only a hint, because it may be right.
5. Django saves the report and puts the pictures in Supabase Storage. A project keeps its latest report. "Let FINGO fix this" sends the problems to the AI as a change.

Here generated code does run on our side, so the browser is on its own:

- It is a separate process and, in production, a separate user without secrets. It starts for one test and ends with it.
- [execution/tester/proxy.py](execution/tester/proxy.py) is its only way out. It connects to public addresses on port 443 only, so a page cannot reach the database, Redis or any other internal address.
- Every page has a time and memory limit, and what comes back is checked before it is saved.
- Chromium's own sandbox is on where the host allows it. The log says "The browser's own sandbox is on" or "off" at the start.

## Download

"Download ZIP" is a background job in [backend/apps/exports/export.py](backend/apps/exports/export.py). It packs the saved files byte for byte, opens the finished archive again and compares it with the project, and only then stores it in Supabase Storage. An archive that is damaged or incomplete is never offered.

- Images and videos go from storage to disk to the archive in small parts, so large ones do not fill the memory.
- A project keeps its latest archive. If nothing changed since, the next download uses it again.
- The link needs a sign-in to get, and works for one minute.
- A download can have 50 MB at most, which is the limit of Supabase's free plan.
- Links that start with `/` and script modules do not work when a page is opened from a folder. The project page says so when a website has them.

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

## Security

- **Ownership.** Every query starts from the signed-in user. [backend/tests/test_hardening.py](backend/tests/test_hardening.py) finds all endpoints by itself and tries each one signed out and as someone else, so a new one without a check fails the tests.
- **HTTPS only.** Plain HTTP is sent on to HTTPS, browsers remember that for a year, and cookies are never sent without it. Django's own deployment check runs in the tests and must be free of warnings.
- **Content Security Policy.** The app's pages run only scripts from their own address, load pictures only from Supabase Storage, and show only the preview in a frame. No other website can put FINGO in a frame. See [backend/apps/core/security.py](backend/apps/core/security.py).
- **Limits.** Sign-up, login and everything behind them have one, for each user or, before the sign-in, for each address. The numbers are in `REST_FRAMEWORK` in [backend/config/settings.py](backend/config/settings.py). They are counted in Redis. `REGISTER_LIMIT` sets the one for new accounts.
- **Uploads** are checked by their content and not only by their name, and have limits for each file and project.
- **No admin site.** The project does not use Django's, so it is not there to attack.
- **Generated code** never runs next to a secret, see [Preview](#preview) and [Tests](#tests).

## Operations

- **Logs.** Every line carries the correlation ID of its request. Look one up with `railway logs --service worker | grep <id>`. Each night the worker logs how many jobs failed that day.
- **Health.** Railway puts a new version online only after its health check passes. A free service such as UptimeRobot can watch `/api/v1/health/live`, but it wakes the app each time, and awake all month it costs more than the free $5.
- **A stuck worker.** The worker touches `WORKER_ALIVE_FILE` every 15 seconds. If it has not for 20 minutes, the container ends itself and Railway starts it again. Its jobs continue.
- **Housekeeping.** Each night the worker deletes expired sessions, and jobs that ended more than 30 days ago.
- **Backups.** Supabase's free plan has none, so run `make backup` now and then, and always before a risky change. The file holds personal data. It does not have the images, which are in Supabase Storage.
- **Going back.** The Railway dashboard can put an earlier deployment back online with "Rollback". It does not undo migrations.

## Deployment

FINGO runs on [Railway](https://railway.com), whose Free plan needs no payment card. The [Dockerfile](Dockerfile) packages Django with the built React app, and [.railway/railway.ts](.railway/railway.ts) describes the services, migrations and health check.

```sh
npm --prefix .railway ci
railway config plan          # preview changes to services or settings
railway up --service fingo   # deploy the site, and migrate the database
railway up --service worker  # deploy the same code to the background worker
```

Live at <https://fingo-production-d8482b14.up.railway.app>. Pushing to GitHub does not deploy.

- The Free plan allows three services and $5 of usage a month. FINGO uses all three: the app, the Celery worker and Redis. The worker with the preview service needs about 390 MB of memory and never sleeps, which costs roughly $3.90 of the $5, and Redis $0.30. The app sleeps after ten quiet minutes and takes about six seconds to wake up. Awake all month, it would cost $1.70 and the total would be over $5, so there is room for about 14 hours a day.
- The execution service would be a fourth service, so it runs in the worker's container, on the worker's public address. So does the test browser. [scripts/start-worker](scripts/start-worker) starts them as different users, and only the worker can read its keys. If one of them stops, Railway starts all of them again.
- When the monthly usage runs out, Railway stops the services until the next month. It cannot charge without a card.

## Design decisions

- **One origin for the browser.** Vite proxies `/api` to Django, and in production Django serves the built app itself. Session cookies stay first-party and no CORS rules are needed.
- **The user model came first.** Django cannot easily change it after the first migration, so sign-in by email and UUID keys were set up in Phase 1.
- **The execution service gets no secrets.** It has its own `.env` with only a shared token, because it sits closest to untrusted generated code.
- **Closed by default.** API endpoints require sign-in unless they opt out. Missing secrets stop startup.
- **Background work is a row in Postgres first.** `enqueue()` in `apps/jobs/service.py` saves the job in the same transaction as the change that needs it, and Celery only gets its ID. Every 15 seconds a relay sends what was not sent, retries what failed for a moment, and rescues jobs whose worker died. Redis can lose everything without losing work.
- **Jobs can run twice, but count once.** A worker claims a job in one statement, a late worker cannot overwrite a newer attempt, and clients can send an `Idempotency-Key` so that a repeated request does not start a second job.
- **One correlation ID** follows a request into its jobs and every log line. It is in the `X-Correlation-ID` header of every response.
- **AI answers are untrusted input.** Real answers have been valid JSON marked as finished with a page that stopped in the middle of a tag, so completeness is checked and not assumed.
- **CodeMirror is loaded on demand.** It is larger than the rest of the app together, so it comes only when someone opens a text file.
- **The sea is one WebGL shader** in `frontend/src/features/ocean/`, shared by the landing page and, slightly blurred, the background of every other page. It has no animation library and no video. It stops when the tab is hidden, lowers its resolution on slow devices, stays still for people who prefer reduced motion, and is replaced by a plain background without WebGL or a graphics chip.
- **No idle connections.** Opening a connection to Redis or the database takes up to half a second on the host, so requests share them (`DB_POOL_IDLE_SECONDS` turns that on for the database). Soon after the last request the app closes them, because an open one would keep the app from sleeping. See [backend/apps/core/cache.py](backend/apps/core/cache.py).
- **Django 5.2 LTS** rather than 6.1, for its longer support window.

## What V1 does not have

- A way to reset a forgotten password or confirm an email address. Both need an email service.
- A button to delete an account.
- Thumbnails, or any other processing of uploaded images and videos.
- More than one website test at a time, because the free plan allows 1 GB of memory.
- Automatic deployments and backups.
