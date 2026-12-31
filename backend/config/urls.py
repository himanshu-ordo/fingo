from django.conf import settings
from django.contrib import admin
from django.urls import include, path, re_path

from apps.core import frontend

urlpatterns = [
    path("admin/", admin.site.urls),
    path("api/v1/", include("apps.core.urls")),
    path("api/v1/", include("apps.accounts.urls")),
    path("api/v1/", include("apps.projects.urls")),
    path("api/v1/", include("apps.jobs.urls")),
    path("api/v1/", include("apps.ai.urls")),
    path("api/v1/", include("apps.testing.urls")),
    path("api/v1/", include("apps.exports.urls")),
]

if settings.FRONTEND_DIST:
    # Unknown API, admin and asset addresses must stay 404s, not become the home page.
    urlpatterns.append(re_path(r"^(?!api/|admin/|static/|assets/).*$", frontend.index))

# Errors raised outside DRF use the same JSON shape as the rest of the API.
handler404 = "apps.core.api.not_found"
handler500 = "apps.core.api.server_error"
