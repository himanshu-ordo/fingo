"""Client for the internal FastAPI execution service."""

from typing import Any

import httpx
from django.conf import settings


class ExecutionServiceError(Exception):
    """The execution service could not be reached or refused the request."""


def _request(method: str, path: str) -> dict[str, Any]:
    if not settings.EXECUTION_SERVICE_URL:
        raise ExecutionServiceError("EXECUTION_SERVICE_URL is not set.")
    try:
        response = httpx.request(
            method,
            f"{settings.EXECUTION_SERVICE_URL.rstrip('/')}{path}",
            headers={"X-Internal-Token": settings.EXECUTION_SERVICE_TOKEN},
            timeout=settings.EXECUTION_SERVICE_TIMEOUT,
        )
        response.raise_for_status()
        return response.json()
    except (httpx.HTTPError, ValueError) as exc:
        raise ExecutionServiceError(f"{method} {path} failed: {exc}") from exc


def ping() -> dict[str, Any]:
    """Prove the service is reachable and accepts our token."""
    return _request("GET", "/internal/v1/ping")
