from uuid import UUID

from rest_framework import status
from rest_framework.request import Request
from rest_framework.response import Response

from apps.ai import generate, providers
from apps.core.api import ServiceUnavailable, success
from apps.core.throttling import UserThrottle
from apps.jobs.views import idempotency_key, job_data
from apps.projects.views import ProjectFilesView

RECENT = 10


class GenerateThrottle(UserThrottle):
    scope = "ai_generate"


class GenerationListView(ProjectFilesView):
    def get_throttles(self) -> list[UserThrottle]:
        return [GenerateThrottle()] if self.request.method == "POST" else []

    def get(self, request: Request, project_id: UUID) -> Response:
        """What the build panel needs. `recent` are jobs, newest first."""
        recent = self.project().generations.select_related("job")[:RECENT]
        return success(
            {
                "enabled": providers.is_enabled(),
                "sent_to": providers.company(),
                "recent": [job_data(generation.job) for generation in recent],
            }
        )

    def post(self, request: Request, project_id: UUID) -> Response:
        project = self.project()
        if not providers.is_enabled():
            raise ServiceUnavailable("Building with AI is not set up here.")
        job = generate.start(project, request.user, idempotency_key(request))
        return success(job_data(job), status.HTTP_202_ACCEPTED)
