import logging
from typing import Any
from uuid import UUID

from django.conf import settings
from rest_framework import status
from rest_framework.request import Request
from rest_framework.response import Response

from apps.core import storage
from apps.core.api import ServiceUnavailable, success
from apps.core.throttling import ApiThrottle, Throttle, UserThrottle
from apps.jobs.views import idempotency_key, job_data
from apps.projects import files
from apps.projects.models import Project
from apps.projects.views import ProjectFilesView
from apps.testing import pipeline
from apps.testing.models import TestRun

logger = logging.getLogger(__name__)

PICTURE_SECONDS = 60 * 60


class TestThrottle(UserThrottle):
    scope = "website_test"


class TestListView(ProjectFilesView):
    def get_throttles(self) -> list[Throttle]:
        return [TestThrottle()] if self.request.method == "POST" else [ApiThrottle()]

    def get(self, request: Request, project_id: UUID) -> Response:
        """What the test panel needs: the newest test, and the newest report there is."""
        project = self.project()
        runs = project.test_runs.select_related("job")
        latest = runs.first()
        done = runs.filter(report__isnull=False).first()
        return success(
            {
                "enabled": bool(settings.EXECUTION_SERVICE_URL),
                "latest": job_data(latest.job) if latest else None,
                "report": report_data(project, done) if done else None,
            }
        )

    def post(self, request: Request, project_id: UUID) -> Response:
        """Test the saved files. Answers with a job."""
        project = self.project()
        if not settings.EXECUTION_SERVICE_URL:
            raise ServiceUnavailable("Testing is not set up here.")
        job = pipeline.start(project, request.user, idempotency_key(request))
        return success(job_data(job), status.HTTP_202_ACCEPTED)


def report_data(project: Project, run: TestRun) -> dict[str, Any]:
    try:
        links = storage.links(run.pictures, PICTURE_SECONDS)
    except storage.StorageError:
        logger.exception("The report has no pictures")
        links = {}
    pages = [
        {
            **page,
            "pictures": {
                size: links[key] for size, key in page["pictures"].items() if key in links
            },
        }
        for page in run.report["pages"]
    ]
    return {
        **run.report,
        "pages": pages,
        "outdated": run.fingerprint != files.fingerprint(project),
        "created_at": run.created_at,
    }
