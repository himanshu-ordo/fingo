# The public FINGO service: Django, plus the built React app that it serves.
# One address for both keeps session cookies first-party.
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
ENV PATH=/app/.venv/bin:$PATH FRONTEND_DIST=/frontend
# Placeholders for this one command only. Real values come from the host.
RUN SECRET_KEY=build DATABASE_URL=postgresql://build REDIS_URL=redis://build \
    python manage.py collectstatic --noinput
RUN useradd --system --create-home fingo
USER fingo
CMD ["sh", "-c", "exec gunicorn config.wsgi --bind [::]:${PORT:-8000} --workers 1 --threads 8 --access-logfile -"]
