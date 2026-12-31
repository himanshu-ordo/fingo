from collections.abc import Callable
from urllib.parse import urlsplit

from django.conf import settings
from django.http import HttpRequest, HttpResponse


def content_policy() -> str:
    """What FINGO's own pages may load. Even if someone got a script into one, it would not run."""
    storage, preview = (_origin(url) for url in (settings.SUPABASE_URL, settings.PREVIEW_URL))
    return "; ".join(
        [
            "default-src 'none'",
            "script-src 'self'",
            # The code editor and React set styles from scripts.
            "style-src 'self' 'unsafe-inline'",
            "font-src 'self' data:",
            f"img-src 'self' data: blob: {storage}".strip(),
            f"media-src 'self' {storage}".strip(),
            "connect-src 'self'",
            f"frame-src {preview or "'none'"}",
            "manifest-src 'self'",
            "form-action 'self'",
            "base-uri 'none'",
            "frame-ancestors 'none'",
        ]
    )


def _origin(url: str) -> str:
    parts = urlsplit(url)
    return f"{parts.scheme}://{parts.netloc}" if parts.netloc else ""


class SecurityHeadersMiddleware:
    """What Django's own SecurityMiddleware leaves out."""

    def __init__(self, get_response: Callable[[HttpRequest], HttpResponse]) -> None:
        self.get_response = get_response
        self.headers = {
            "Content-Security-Policy": content_policy(),
            "Permissions-Policy": "camera=(), microphone=(), geolocation=(), payment=(), usb=()",
        }

    def __call__(self, request: HttpRequest) -> HttpResponse:
        response = self.get_response(request)
        for name, value in self.headers.items():
            response.setdefault(name, value)
        if request.path.startswith("/api/"):
            # Answers belong to one person, so nobody in between may keep them.
            response.setdefault("Cache-Control", "no-store")
        return response
