from pathlib import Path

from django.conf import settings
from django.http import FileResponse, HttpRequest
from django.views.decorators.cache import never_cache


@never_cache
def index(request: HttpRequest) -> FileResponse:
    """Serve the React app for any page address, so React Router can handle it."""
    return FileResponse((Path(settings.FRONTEND_DIST) / "index.html").open("rb"))
