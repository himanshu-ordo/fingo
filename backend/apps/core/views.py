import logging
from uuid import UUID

import redis
from celery.result import AsyncResult
from django.conf import settings
from django.http import Http404
from rest_framework import status
from rest_framework.permissions import AllowAny
from rest_framework.request import Request
from rest_framework.response import Response
from rest_framework.views import APIView

from apps.core import checks
from apps.core.api import ServiceUnavailable, success
from apps.core.dispatch import dispatch
from apps.core.tasks import heartbeat

logger = logging.getLogger(__name__)

# Celery's internal states, reduced to what a client needs to know.
TASK_STATUS = {
    "PENDING": "pending",
    "RETRY": "pending",
    "STARTED": "running",
    "SUCCESS": "succeeded",
    "FAILURE": "failed",
    "REVOKED": "failed",
}


class PublicView(APIView):
    authentication_classes = []
    permission_classes = [AllowAny]
    throttle_classes = []


class LivenessView(PublicView):
    """The process is up. Says nothing about its dependencies."""

    def get(self, request: Request) -> Response:
        return success({"status": "ok"})


class ReadinessView(PublicView):
    """The process can serve traffic. Used as the host's health check.

    The execution service is left out on purpose: an outage there must not take
    the whole API out of rotation.
    """

    def get(self, request: Request) -> Response:
        components = checks.run({"database": checks.check_database, "redis": checks.check_redis})
        ready = all(value == "ok" for value in components.values())
        return success(
            {"status": "ok" if ready else "error", "components": components},
            status.HTTP_200_OK if ready else status.HTTP_503_SERVICE_UNAVAILABLE,
        )


class DiagnosticView(PublicView):
    """Unauthenticated, so it does not exist unless ENABLE_DIAGNOSTICS is on."""

    def initial(self, request: Request, *args: object, **kwargs: object) -> None:
        if not settings.ENABLE_DIAGNOSTICS:
            raise Http404
        super().initial(request, *args, **kwargs)


class SystemStatusView(DiagnosticView):
    def get(self, request: Request) -> Response:
        components = checks.run(
            {
                "database": checks.check_database,
                "redis": checks.check_redis,
                "execution": checks.check_execution,
            }
        )
        healthy = all(value == "ok" for value in components.values())
        return success({"status": "ok" if healthy else "degraded", "components": components})


class HeartbeatCreateView(DiagnosticView):
    def post(self, request: Request) -> Response:
        result = dispatch(heartbeat)
        return success({"id": result.id, "status": "pending"}, status.HTTP_202_ACCEPTED)


class HeartbeatDetailView(DiagnosticView):
    def get(self, request: Request, task_id: UUID) -> Response:
        result = AsyncResult(str(task_id))
        try:
            state, value = result.state, result.result
        except redis.RedisError as exc:
            logger.exception("Could not read the heartbeat result")
            raise ServiceUnavailable from exc
        return success(
            {
                "id": str(task_id),
                "status": TASK_STATUS.get(state, "pending"),
                # On failure the value is the exception, which stays in the logs.
                "result": value if state == "SUCCESS" else None,
            }
        )
