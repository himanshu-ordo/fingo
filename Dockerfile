# One image for two services. The default command is the public site: Django, plus the built React
# app that it serves, on one address so that session cookies stay first-party.
# `start-worker` is the background worker with the preview service beside it.
FROM node:24-slim AS frontend
WORKDIR /src
COPY frontend/package.json frontend/package-lock.json ./
RUN npm ci
COPY frontend/ ./
RUN npm run build

FROM python:3.13-slim
COPY --from=ghcr.io/astral-sh/uv:0.14 /uv /usr/local/bin/uv
ENV PYTHONUNBUFFERED=1 PYTHONDONTWRITEBYTECODE=1 UV_LINK_MODE=copy UV_PYTHON_DOWNLOADS=never
WORKDIR /app
COPY backend/pyproject.toml backend/uv.lock ./
RUN uv sync --frozen --no-dev
COPY backend/ ./
COPY --from=frontend /src/dist /frontend
COPY execution/ /execution/
RUN cd /execution && uv sync --frozen --no-dev
COPY scripts/as-user scripts/start-worker /usr/local/bin/
ENV PATH=/app/.venv/bin:$PATH FRONTEND_DIST=/frontend
# Placeholders for this one command only. Real values come from the host.
RUN SECRET_KEY=build DATABASE_URL=postgresql://build REDIS_URL=redis://build \
    python manage.py collectstatic --noinput
# Starts as root only to give up its rights: `fingo` runs our code, and `preview` serves websites
# that the AI wrote and cannot read what `fingo` knows.
RUN chmod 755 /usr/local/bin/as-user /usr/local/bin/start-worker \
    && useradd --system --create-home fingo && useradd --system --no-create-home preview
CMD ["sh", "-c", "exec as-user fingo gunicorn config.wsgi --bind [::]:${PORT:-8000} --workers 1 --threads 8 --access-logfile -"]
