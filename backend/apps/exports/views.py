import logging
from uuid import UUID

from django.conf import settings
from rest_framework import status
from rest_framework.generics import get_object_or_404
from rest_framework.request import Request
from rest_framework.response import Response

from apps.core import storage
from apps.core.api import ServiceUnavailable, success
from apps.core.throttling import UserThrottle
from apps.exports import export
from apps.jobs.views import idempotency_key, job_data
from apps.projects.views import ProjectFilesView

logger = logging.getLogger(__name__)

# The browser follows it at once. A download that has begun goes on after that.
LINK_SECONDS = 60


class ExportThrottle(UserThrottle):
    scope = "export"


class ExportListView(ProjectFilesView):
    def get_throttles(self) -> list[UserThrottle]:
        return [ExportThrottle()]

    def post(self, request: Request, project_id: UUID) -> Response:
        """Pack the saved files. Answers with a job, which is done already if nothing changed."""
        project = self.project()
        if not settings.SUPABASE_URL:
            raise ServiceUnavailable("Downloads are not set up here.")
        job = export.start(project, request.user, idempotency_key(request))
        return success(job_data(job), status.HTTP_202_ACCEPTED)


class ExportLinkView(ProjectFilesView):
    def get(self, request: Request, project_id: UUID, export_id: UUID) -> Response:
        """A link to the archive that anyone can use, but only for a minute."""
        found = get_object_or_404(self.project().exports.exclude(fingerprint=""), pk=export_id)
        try:
            url = storage.link(found.storage_key, LINK_SECONDS, download=found.name)
        except storage.StorageError as exc:
            logger.exception("The download has no link")
            message = "Downloads do not work right now. Try again shortly."
            raise ServiceUnavailable(message) from exc
        return success({"url": url})
