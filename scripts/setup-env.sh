#!/usr/bin/env bash
# Creates backend/.env and execution/.env with fresh secrets. Leaves existing files alone.
set -euo pipefail
cd "$(dirname "$0")/.."

if [[ -e backend/.env || -e execution/.env ]]; then
  echo "backend/.env or execution/.env already exists; not changing either."
  exit 0
fi

umask 077
secret="$(openssl rand -hex 32)"
token="$(openssl rand -hex 32)"
sed -e "s/^SECRET_KEY=.*/SECRET_KEY=$secret/" \
    -e "s/^EXECUTION_SERVICE_TOKEN=.*/EXECUTION_SERVICE_TOKEN=$token/" \
    backend/.env.example > backend/.env
sed -e "s/^INTERNAL_TOKEN=.*/INTERNAL_TOKEN=$token/" execution/.env.example > execution/.env
echo "Created backend/.env and execution/.env"
