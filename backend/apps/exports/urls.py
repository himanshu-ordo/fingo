from django.urls import path

from apps.exports import views

urlpatterns = [
    path("projects/<uuid:project_id>/exports", views.ExportListView.as_view(), name="export-list"),
    path(
        "projects/<uuid:project_id>/exports/<uuid:export_id>/link",
        views.ExportLinkView.as_view(),
        name="export-link",
    ),
]
