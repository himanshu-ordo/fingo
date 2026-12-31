from uuid import UUID

from rest_framework import serializers, status
from rest_framework.request import Request
from rest_framework.response import Response

from apps.ai import generate, providers
from apps.core.api import ServiceUnavailable, success
from apps.core.throttling import ApiThrottle, Throttle, UserThrottle
from apps.jobs.views import idempotency_key, job_data
from apps.projects.views import ProjectFilesView

RECENT = 10


class NewGenerationSerializer(serializers.Serializer):
    instruction = serializers.CharField(
        max_length=2000,
        required=False,
        error_messages={"blank": "Say what FINGO should change."},
    )


class GenerateThrottle(UserThrottle):
    scope = "ai_generate"


class GenerationListView(ProjectFilesView):
    def get_throttles(self) -> list[Throttle]:
        return [GenerateThrottle()] if self.request.method == "POST" else [ApiThrottle()]

    def get(self, request: Request, project_id: UUID) -> Response:
        """What the build panel needs. `recent` are jobs, newest first."""
        recent = self.project().generations.select_related("job")[:RECENT]
        return success(
            {
                "enabled": providers.is_enabled(),
                "sent_to": providers.company(),
                "recent": [
                    {**job_data(generation.job), "instruction": generation.instruction}
                    for generation in recent
                ],
            }
        )

    def post(self, request: Request, project_id: UUID) -> Response:
        """Build a website, or change the one there is if the body has an `instruction`."""
        project = self.project()
        data = NewGenerationSerializer(data=request.data)
        data.is_valid(raise_exception=True)
        if not providers.is_enabled():
            raise ServiceUnavailable("Building with AI is not set up here.")
        job = generate.start(
            project,
            request.user,
            idempotency_key(request),
            data.validated_data.get("instruction", ""),
        )
        return success(job_data(job), status.HTTP_202_ACCEPTED)
