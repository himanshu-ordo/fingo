from django.contrib import admin
from django.urls import include, path

urlpatterns = [
    path("admin/", admin.site.urls),
    path("api/v1/", include("apps.core.urls")),
]

# Errors raised outside DRF use the same JSON shape as the rest of the API.
handler404 = "apps.core.api.not_found"
handler500 = "apps.core.api.server_error"
