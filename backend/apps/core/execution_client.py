"""Client for the internal FastAPI execution service."""

from typing import Any
from uuid import UUID

import httpx
from django.conf import settings


class ExecutionServiceError(Exception):
    """The execution service could not be reached or refused the request."""


def _request(method: str, path: str, *, timeout: float | None = None, **options: Any) -> Any:
    if not settings.EXECUTION_SERVICE_URL:
        raise ExecutionServiceError("EXECUTION_SERVICE_URL is not set.")
    try:
        response = httpx.request(
            method,
            f"{settings.EXECUTION_SERVICE_URL.rstrip('/')}{path}",
            headers={"X-Internal-Token": settings.EXECUTION_SERVICE_TOKEN},
            timeout=timeout or settings.EXECUTION_SERVICE_TIMEOUT,
            **options,
        )
        response.raise_for_status()
        return response.json() if response.content else None
    except (httpx.HTTPError, ValueError) as exc:
        raise ExecutionServiceError(f"{method} {path} failed: {exc}") from exc


def ping() -> dict[str, Any]:
    """Prove the service is reachable and accepts our token."""
    return _request("GET", "/internal/v1/ping")


def save_preview(project_id: UUID, files: list[dict[str, Any]]) -> dict[str, Any]:
    """Show these files. Returns the path of the preview and its revision."""
    return _request("PUT", f"/internal/v1/previews/{project_id}", timeout=20, json={"files": files})


def test_website(files: list[dict[str, Any]]) -> dict[str, Any]:
    """Try these files in a real browser, which takes up to a few minutes."""
    return _request("POST", "/internal/v1/tests", timeout=230, json={"files": files})


def close_preview(project_id: str) -> None:
    _request("DELETE", f"/internal/v1/previews/{project_id}")
