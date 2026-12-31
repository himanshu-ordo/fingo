.PHONY: backup rehearsal setup supabase storage gemini infra migrate dev test test-integration e2e lint

setup:            ## Install dependencies and create local .env files
	./scripts/setup-env.sh
	cd backend && uv sync
	cd execution && uv sync && uv run playwright install --only-shell chromium
	cd frontend && npm ci && npx playwright install chromium

supabase:         ## Connect to Supabase, secure it and run migrations
	cd backend && uv run python ../scripts/connect_supabase.py

storage:          ## Connect to Supabase Storage for images and other assets
	cd backend && uv run python ../scripts/connect_storage.py

gemini:           ## Check and save the Gemini API key
	cd backend && uv run python ../scripts/connect_gemini.py

infra:            ## Start local Postgres and Redis
	docker compose up -d --wait

migrate: infra
	cd backend && uv run python manage.py migrate

dev: migrate      ## Run Django, Celery, FastAPI, the test browser and Vite
	./scripts/dev.sh

test: infra       ## Unit tests for all three codebases
	cd backend && uv run pytest
	cd execution && uv run pytest
	cd frontend && npm test

test-integration: infra  ## A real Celery worker against real Redis and Postgres
	cd backend && uv run pytest -m integration

e2e:              ## Browser test through every service (needs `make dev` running)
	cd frontend && npm run e2e

backup:           ## Save the production database to backups/ on this machine
	./scripts/backup

rehearsal:        ## The production image and settings, with every browser test against them
	./scripts/rehearse

lint:
	cd backend && uv run ruff check . ../scripts && uv run ruff format --check . ../scripts
	cd execution && uv run ruff check . && uv run ruff format --check .
	cd frontend && npm run lint && npx tsc -b
