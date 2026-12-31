"""Client for Supabase Storage, which holds images, videos and other large files.

The bucket is private. Browsers get links that work for a few minutes only.
"""

import logging
from collections.abc import Sequence
from typing import IO, Any
from urllib.parse import quote

import httpx
from django.conf import settings

logger = logging.getLogger(__name__)

LINK_SECONDS = 10 * 60


class StorageError(Exception):
    """Storage could not be reached or refused the request."""


def _request(method: str, path: str, *, timeout: float = 15, **options: Any) -> httpx.Response:
    if not settings.SUPABASE_URL:
        raise StorageError("SUPABASE_URL is not set.")
    key = settings.SUPABASE_SECRET_KEY
    headers = {"apikey": key, "Authorization": f"Bearer {key}", **options.pop("headers", {})}
    try:
        response = httpx.request(
            method,
            f"{settings.SUPABASE_URL.rstrip('/')}/storage/v1{path}",
            headers=headers,
            timeout=timeout,
            **options,
        )
        response.raise_for_status()
        return response
    except httpx.HTTPStatusError as exc:
        detail = exc.response.text[:300]
        raise StorageError(f"{method} {path}: {exc.response.status_code} {detail}") from exc
    except httpx.HTTPError as exc:
        raise StorageError(f"{method} {path}: {exc!r}") from exc


def _bucket() -> str:
    return quote(settings.SUPABASE_STORAGE_BUCKET, safe="")


def upload(
    key: str, content: IO[bytes], size: int, content_type: str, *, replace: bool = False
) -> None:
    """Send a file in chunks, so a large one is never fully in memory."""
    content.seek(0)
    _request(
        "POST",
        f"/object/{_bucket()}/{quote(key)}",
        content=iter(lambda: content.read(64 * 1024), b""),
        headers={
            "Content-Type": content_type,
            "Content-Length": str(size),
            "x-upsert": "true" if replace else "false",
        },
        timeout=60,
    )


def delete(keys: Sequence[str]) -> None:
    """Deleting something that is already gone is not an error."""
    if keys:
        _request("DELETE", f"/object/{_bucket()}", json={"prefixes": list(keys)})


def link(key: str) -> str:
    """A link that anyone can open for the next few minutes."""
    path = f"/object/sign/{_bucket()}/{quote(key)}"
    signed = _request("POST", path, json={"expiresIn": LINK_SECONDS}).json()["signedURL"]
    return f"{settings.SUPABASE_URL.rstrip('/')}/storage/v1{signed}"


def links(keys: Sequence[str], seconds: int) -> dict[str, str]:
    """Links to several objects at once, by key."""
    if not keys:
        return {}
    body = {"expiresIn": seconds, "paths": list(keys)}
    signed = _request("POST", f"/object/sign/{_bucket()}", json=body).json()
    found = {one["path"]: one["signedURL"] for one in signed if one.get("signedURL")}
    if missing := set(keys) - found.keys():
        # The rest of the website can still be shown.
        logger.warning("Storage has no %s", ", ".join(sorted(missing)))
    base = f"{settings.SUPABASE_URL.rstrip('/')}/storage/v1"
    return {key: base + path for key, path in found.items()}
