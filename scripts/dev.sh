#!/usr/bin/env bash
# Runs all five processes. Ctrl-C stops them together.
set -euo pipefail
cd "$(dirname "$0")/.."

pids=()
cleanup() {
  trap - EXIT INT TERM
  kill "${pids[@]}" 2>/dev/null || true
  wait 2>/dev/null || true
}
trap cleanup EXIT INT TERM

(cd backend && exec uv run python manage.py runserver 127.0.0.1:8000) & pids+=($!)
(cd backend && exec uv run celery -A config worker --beat --concurrency 2 --loglevel INFO) & pids+=($!)
(cd execution && exec uv run uvicorn app.main:create_app --factory --reload --port 8100) & pids+=($!)
(cd execution && exec uv run python -m tester.serve) & pids+=($!)
(cd frontend && exec npm run dev) & pids+=($!)

# macOS ships bash 3.2, which has no `wait -n`: poll, and stop everything if one exits.
while true; do
  for pid in "${pids[@]}"; do
    kill -0 "$pid" 2>/dev/null || { echo "A process exited; stopping the rest."; exit 1; }
  done
  sleep 1
done
