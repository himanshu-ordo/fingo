import re
from typing import Any
from uuid import UUID

from rest_framework.exceptions import ValidationError
from rest_framework.generics import get_object_or_404
from rest_framework.request import Request
from rest_framework.response import Response
from rest_framework.views import APIView

from apps.core.api import success
from apps.core.throttling import UserThrottle
from apps.jobs.models import Job


class JobCreateThrottle(UserThrottle):
    scope = "job_create"


class JobDetailView(APIView):
    def get(self, request: Request, job_id: UUID) -> Response:
        return success(
            job_data(get_object_or_404(Job.objects.filter(owner=request.user), pk=job_id))
        )


def job_data(job: Job) -> dict[str, Any]:
    failed = job.status == Job.Status.FAILED
    return {
        "id": str(job.pk),
        "kind": job.kind,
        "status": job.status,
        "progress": job.progress,
        "result": job.result,
        "error": {"code": job.error_code, "message": job.error_message} if failed else None,
        "correlation_id": str(job.correlation_id),
        "created_at": job.created_at,
        "started_at": job.started_at,
        "finished_at": job.finished_at,
    }


def idempotency_key(request: Request) -> str:
    """Clients send one key per intention, so that a repeated request does not start twice."""
    key = request.headers.get("Idempotency-Key", "")
    if key and not re.fullmatch(r"[\w-]{8,100}", key, re.ASCII):
        raise ValidationError({"Idempotency-Key": ["Use 8 to 100 letters, digits, - or _."]})
    return key
