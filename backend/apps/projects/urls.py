from django.urls import path

from apps.projects import views

urlpatterns = [
    path("projects", views.ProjectListView.as_view(), name="project-list"),
    path("projects/<uuid:project_id>", views.ProjectDetailView.as_view(), name="project-detail"),
    path("projects/<uuid:project_id>/files", views.FileListView.as_view(), name="file-list"),
    path("projects/<uuid:project_id>/checks", views.ProjectCheckView.as_view(), name="check"),
    path(
        "projects/<uuid:project_id>/files/upload",
        views.FileUploadView.as_view(),
        name="file-upload",
    ),
    path(
        "projects/<uuid:project_id>/files/<uuid:file_id>",
        views.FileDetailView.as_view(),
        name="file-detail",
    ),
    path("projects/<uuid:project_id>/preview", views.ProjectPreviewView.as_view(), name="preview"),
    path(
        "projects/<uuid:project_id>/snapshots",
        views.SnapshotListView.as_view(),
        name="snapshot-list",
    ),
    path(
        "projects/<uuid:project_id>/snapshots/<uuid:snapshot_id>",
        views.SnapshotDetailView.as_view(),
        name="snapshot-detail",
    ),
    path(
        "projects/<uuid:project_id>/snapshots/<uuid:snapshot_id>/restore",
        views.SnapshotRestoreView.as_view(),
        name="snapshot-restore",
    ),
]
