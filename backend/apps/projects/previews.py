"""Shows a project's files as a website, on another address than FINGO's.

The execution service serves them. It only gets what it has to show, never a password or a key.
"""

import logging

from django.conf import settings

from apps.core import execution_client, storage
from apps.core.api import Conflict, ServiceUnavailable
from apps.projects.models import Project

logger = logging.getLogger(__name__)

MAX_TEXT_BYTES = 10 * 1024 * 1024
# A little longer than the service keeps a preview at most.
LINK_SECONDS = 2 * 60 * 60 + 5 * 60


def show(project: Project) -> dict[str, str | int]:
    """Start a preview, or update the one there is. Returns its address and revision."""
    if not settings.PREVIEW_URL or not settings.EXECUTION_SERVICE_URL:
        raise ServiceUnavailable("The preview is not set up here.")
    try:
        preview = execution_client.save_preview(project.pk, files_to_show(project))
    except execution_client.ExecutionServiceError as exc:
        logger.exception("The preview failed")
        raise ServiceUnavailable("The preview does not work right now. Try again shortly.") from exc
    return {
        "url": settings.PREVIEW_URL.rstrip("/") + preview["path"],
        "revision": preview["revision"],
    }


def files_to_show(project: Project) -> list[dict[str, str]]:
    """The files as the execution service wants them. Images are links that work for a while."""
    rows = list(project.files.values_list("path", "content_type", "size", "storage_key"))
    if not any(path == "index.html" for path, *_ in rows):
        raise Conflict("The preview needs a file called index.html.", code="no_start_page")
    if sum(size for _, _, size, key in rows if not key) > MAX_TEXT_BYTES:
        limit = MAX_TEXT_BYTES // (1024 * 1024)
        raise Conflict(f"The preview can show {limit} MB of text at most.", code="too_large")

    # If storage is down, the rest of the website is still worth seeing.
    try:
        links = storage.links([key for *_, key in rows if key], LINK_SECONDS)
    except storage.StorageError:
        logger.exception("The preview has no images")
        links = {}
    return [
        {"path": path, "content_type": kind, "content": content}
        for path, kind, content in project.files.filter(storage_key="").values_list(
            "path", "content_type", "content"
        )
    ] + [
        {"path": path, "content_type": kind, "link": links[key]}
        for path, kind, _, key in rows
        if key in links
    ]
