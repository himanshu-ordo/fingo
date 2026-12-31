import logging
from typing import Any
from uuid import UUID

from django.db.models import Count, QuerySet
from rest_framework import status
from rest_framework.exceptions import ValidationError
from rest_framework.generics import get_object_or_404
from rest_framework.pagination import BasePagination
from rest_framework.parsers import MultiPartParser
from rest_framework.request import Request
from rest_framework.response import Response
from rest_framework.settings import api_settings
from rest_framework.views import APIView

from apps.core import storage
from apps.core.api import ServiceUnavailable, success
from apps.core.throttling import ApiThrottle, Throttle, UserThrottle
from apps.jobs import service as jobs
from apps.jobs.views import JobCreateThrottle, idempotency_key, job_data
from apps.projects import files, paths, previews, snapshots
from apps.projects.models import Project, ProjectFile, Snapshot
from apps.projects.serializers import (
    FileChangeSerializer,
    FileSerializer,
    NewFileSerializer,
    ProjectSerializer,
    SnapshotSerializer,
    UploadSerializer,
)

logger = logging.getLogger(__name__)


def projects_of(request: Request) -> QuerySet[Project]:
    """The only way views reach projects, so nobody can touch someone else's.

    Another person's project looks the same as one that does not exist.
    """
    return Project.objects.filter(owner=request.user)


class ProjectCreateThrottle(UserThrottle):
    scope = "project_create"


class ProjectListView(APIView):
    def get_throttles(self) -> list[Throttle]:
        return [ProjectCreateThrottle()] if self.request.method == "POST" else [ApiThrottle()]

    def get(self, request: Request) -> Response:
        paginator: BasePagination = api_settings.DEFAULT_PAGINATION_CLASS()
        page = paginator.paginate_queryset(projects_of(request), request, view=self)
        return paginator.get_paginated_response(ProjectSerializer(page, many=True).data)

    def post(self, request: Request) -> Response:
        serializer = ProjectSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        serializer.save(owner=request.user)
        return success(serializer.data, status.HTTP_201_CREATED)


class ProjectDetailView(APIView):
    def get(self, request: Request, project_id: UUID) -> Response:
        project = get_object_or_404(projects_of(request), pk=project_id)
        return success(ProjectSerializer(project).data)

    def delete(self, request: Request, project_id: UUID) -> Response:
        files.delete_project(get_object_or_404(projects_of(request), pk=project_id))
        return Response(status=status.HTTP_204_NO_CONTENT)


class FileWriteThrottle(UserThrottle):
    scope = "file_write"


class FileUploadThrottle(UserThrottle):
    scope = "file_upload"


class ProjectFilesView(APIView):
    """Base for everything below one project."""

    def project(self) -> Project:
        return get_object_or_404(projects_of(self.request), pk=self.kwargs["project_id"])

    def get_throttles(self) -> list[Throttle]:
        return [ApiThrottle()] if self.request.method == "GET" else [FileWriteThrottle()]


class FileListView(ProjectFilesView):
    def get(self, request: Request, project_id: UUID) -> Response:
        # Not paged: a project has at most MAX_FILES files, and the explorer needs them all.
        return success(FileSerializer(self.project().files.defer("content"), many=True).data)

    def post(self, request: Request, project_id: UUID) -> Response:
        project = self.project()
        data = NewFileSerializer(data=request.data)
        data.is_valid(raise_exception=True)
        file = files.create_text(project, **data.validated_data)
        return success(with_content(file), status.HTTP_201_CREATED)


class FileUploadView(ProjectFilesView):
    parser_classes = [MultiPartParser]

    def get_throttles(self) -> list[Throttle]:
        return [FileUploadThrottle()]

    def initial(self, request: Request, *args: Any, **kwargs: Any) -> None:
        # Refused before any of it is read. The extra room is for the form around the file.
        if int(request.META.get("CONTENT_LENGTH") or 0) > paths.MAX_ASSET_BYTES + 64 * 1024:
            limit = paths.MAX_ASSET_BYTES // (1024 * 1024)
            raise ValidationError({"file": [f"This file is too large. The limit is {limit} MB."]})
        super().initial(request, *args, **kwargs)

    def post(self, request: Request, project_id: UUID) -> Response:
        project = self.project()
        data = UploadSerializer(data=request.data)
        data.is_valid(raise_exception=True)
        file = files.create_from_upload(
            project, data.validated_data["path"], data.validated_data["file"]
        )
        return success(FileSerializer(file).data, status.HTTP_201_CREATED)


class FileDetailView(ProjectFilesView):
    def get(self, request: Request, project_id: UUID, file_id: UUID) -> Response:
        return success(with_content(get_object_or_404(self.project().files, pk=file_id)))

    def patch(self, request: Request, project_id: UUID, file_id: UUID) -> Response:
        project = self.project()
        data = FileChangeSerializer(data=request.data)
        data.is_valid(raise_exception=True)
        return success(FileSerializer(files.update(project, file_id, **data.validated_data)).data)

    def delete(self, request: Request, project_id: UUID, file_id: UUID) -> Response:
        files.delete(self.project(), file_id)
        return Response(status=status.HTTP_204_NO_CONTENT)


class ProjectCheckView(ProjectFilesView):
    """Looks for mistakes in the files, such as links to files that do not exist."""

    def get_throttles(self) -> list[Throttle]:
        return [JobCreateThrottle()]

    def post(self, request: Request, project_id: UUID) -> Response:
        job = jobs.enqueue(
            "project.check",
            {"project_id": str(self.project().pk)},
            owner=request.user,
            idempotency_key=idempotency_key(request),
        )
        return success(job_data(job), status.HTTP_202_ACCEPTED)


class PreviewThrottle(UserThrottle):
    scope = "preview"


class ProjectPreviewView(ProjectFilesView):
    def get_throttles(self) -> list[Throttle]:
        return [PreviewThrottle()]

    def post(self, request: Request, project_id: UUID) -> Response:
        """Show the saved files. The address stays the same while the preview is open."""
        return success(previews.show(self.project()))


class SnapshotsView(ProjectFilesView):
    """Base for the versions of a project."""

    def data(self, project: Project, snapshot_id: UUID | None = None) -> Any:
        # Counting drops the order that the model has by default.
        found = project.snapshots.annotate(file_count=Count("files")).order_by("-number")
        shown = get_object_or_404(found, pk=snapshot_id) if snapshot_id else found
        context = {"current": snapshots.current_digest(project)}
        return SnapshotSerializer(shown, many=snapshot_id is None, context=context).data


class SnapshotListView(SnapshotsView):
    def get(self, request: Request, project_id: UUID) -> Response:
        return success(self.data(self.project()))  # Not paged: there are at most MAX_SNAPSHOTS.

    def post(self, request: Request, project_id: UUID) -> Response:
        """Save the files as a version. If one already has exactly these files, return that."""
        project = self.project()
        return success(self.data(project, snapshots.save(project).pk), status.HTTP_201_CREATED)


class SnapshotDetailView(SnapshotsView):
    def get(self, request: Request, project_id: UUID, snapshot_id: UUID) -> Response:
        """Also says which files would change by going back to it."""
        project = self.project()
        snapshot: Snapshot = get_object_or_404(project.snapshots, pk=snapshot_id)
        changes = snapshots.compare(project, snapshot)
        return success({**self.data(project, snapshot_id), "changes": changes})

    def delete(self, request: Request, project_id: UUID, snapshot_id: UUID) -> Response:
        snapshots.delete(self.project(), snapshot_id)
        return Response(status=status.HTTP_204_NO_CONTENT)


class SnapshotRestoreView(SnapshotsView):
    def post(self, request: Request, project_id: UUID, snapshot_id: UUID) -> Response:
        project = self.project()
        return success(self.data(project, snapshots.restore(project, snapshot_id).pk))


def with_content(file: ProjectFile) -> dict[str, Any]:
    """A file with its text, or with a short-lived link if it is an asset."""
    data = {**FileSerializer(file).data, "content": None, "url": None}
    if not file.is_asset:
        data["content"] = file.content
        return data
    try:
        data["url"] = storage.link(file.storage_key)
    except storage.StorageError as exc:
        logger.exception("Could not create a link")
        raise ServiceUnavailable("This file cannot be opened right now.") from exc
    return data
