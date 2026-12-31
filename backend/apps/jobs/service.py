"""The life of a job: queued, sent, run, and tried again or finished."""

import logging
import random
from datetime import timedelta
from typing import Any
from uuid import UUID

import redis
from celery import current_app
from celery.exceptions import SoftTimeLimitExceeded
from django.conf import settings
from django.db import IntegrityError, transaction
from django.db import OperationalError as DatabaseError
from django.db.models import F, Q
from django.utils import timezone
from kombu.exceptions import OperationalError

from apps.accounts.models import User
from apps.core import correlation
from apps.core.api import Conflict
from apps.jobs import registry
from apps.jobs.models import Job

logger = logging.getLogger(__name__)

# A sent job that no worker has started by now may be lost, so it is sent again. If it was only
# waiting in a long queue, the second copy finds the job already taken and does nothing.
RESEND_AFTER = timedelta(minutes=10)
# A job that still runs after this has lost its worker: Celery stops every job before then.
LEASE = timedelta(seconds=settings.CELERY_TASK_TIME_LIMIT + 60)
RETRY_BASE = timedelta(seconds=20)
RELAY_BATCH = 100

GENERIC_ERROR = ("internal_error", "Something went wrong on our side.")


def enqueue(
    kind: str, payload: dict[str, Any], *, owner: User | None = None, idempotency_key: str = ""
) -> Job:
    """Save a job. It runs only if the surrounding transaction is committed.

    With an idempotency key, asking twice gives the first job back instead of a second one.
    """
    if not registry.get(kind):
        raise ValueError(f"Nothing handles {kind} jobs.")
    job = Job(
        kind=kind,
        payload=payload,
        owner=owner,
        idempotency_key=idempotency_key,
        correlation_id=correlation.current(),
        due_at=timezone.now(),
    )
    try:
        with transaction.atomic():
            job.save(force_insert=True)
    except IntegrityError:
        if not idempotency_key:
            raise
        job = Job.objects.get(owner=owner, idempotency_key=idempotency_key)
        if (job.kind, job.payload) != (kind, payload):
            raise Conflict(
                "This idempotency key was already used for something else.",
                code="idempotency_key_reused",
            ) from None
        return job
    transaction.on_commit(lambda: send(job.pk))
    return job


def send(job_id: UUID) -> bool:
    """Hand a job to Celery. If that fails, it stays due and the relay sends it later."""
    waiting = Job.objects.filter(pk=job_id, status=Job.Status.QUEUED)
    # Before sending, because a fast worker may be done before the next line runs.
    waiting.update(due_at=timezone.now() + RESEND_AFTER)
    try:
        # The result is in the table. Waiting for one would keep a connection open.
        current_app.send_task("jobs.run", args=[str(job_id)], ignore_result=True)
    except (OperationalError, redis.RedisError, RuntimeError):
        logger.warning("Job %s could not be sent yet", job_id, exc_info=True)
        waiting.update(due_at=timezone.now())
        return False
    return True


def relay() -> int:
    """Send every job that needs attention. Runs every few seconds."""
    now = timezone.now()
    for job in Job.objects.filter(status=Job.Status.RUNNING, due_at__lte=now)[:RELAY_BATCH]:
        with correlation.use(job.correlation_id):
            logger.warning("Job %s lost its worker during attempt %s", job.pk, job.attempts)
            _try_again_or_fail(job, *GENERIC_ERROR)
    due = Job.objects.filter(status=Job.Status.QUEUED, due_at__lte=now).order_by("due_at")
    sent = 0
    for job_id in due.values_list("pk", flat=True)[:RELAY_BATCH]:
        if not send(job_id):
            break  # Redis is down. The rest would fail too.
        sent += 1
    return sent


def run(job_id: UUID) -> None:
    """Do a job, unless another worker has it or it is already done."""
    job = _take(job_id)
    if not job:
        logger.info("Job %s is already taken or finished", job_id)
        return
    with correlation.use(job.correlation_id):
        logger.info("Job %s (%s) started, attempt %s", job.pk, job.kind, job.attempts)
        kind = registry.get(job.kind)
        if not kind:
            logger.error("Nothing handles %s jobs", job.kind)
            _finish(job, Job.Status.FAILED, error=GENERIC_ERROR)
            return
        try:
            result = kind.handler(job)
        except registry.JobFailed as exc:
            logger.info("Job %s failed: %s", job.pk, exc.code)
            _finish(job, Job.Status.FAILED, error=(exc.code, exc.message))
        except (*kind.retry_on, SoftTimeLimitExceeded, DatabaseError):
            logger.warning("Job %s hit a temporary problem", job.pk, exc_info=True)
            _try_again_or_fail(
                job, "temporarily_unavailable", "A service we need did not answer. Try again later."
            )
        except Exception:
            logger.exception("Job %s failed", job.pk)
            _finish(job, Job.Status.FAILED, error=GENERIC_ERROR)
        else:
            logger.info("Job %s succeeded", job.pk)
            _finish(job, Job.Status.SUCCEEDED, result=result)


def report(job: Job, progress: dict[str, Any]) -> None:
    """Let the user see what a running job is doing."""
    _update(job, progress=progress)


def _take(job_id: UUID) -> Job | None:
    """Claim a job in one statement, so two workers can never both get it."""
    now = timezone.now()
    taken = Job.objects.filter(pk=job_id, status=Job.Status.QUEUED).update(
        status=Job.Status.RUNNING,
        attempts=F("attempts") + 1,
        started_at=now,
        due_at=now + LEASE,
    )
    return Job.objects.get(pk=job_id) if taken else None


def _finish(
    job: Job, status: Job.Status, *, result: Any = None, error: tuple[str, str] = ("", "")
) -> None:
    _update(
        job,
        status=status,
        result=result,
        error_code=error[0],
        error_message=error[1],
        due_at=None,
        finished_at=timezone.now(),
    )


def _try_again_or_fail(job: Job, code: str, message: str) -> None:
    kind = registry.get(job.kind)
    if not kind or job.attempts >= kind.max_attempts:
        _finish(job, Job.Status.FAILED, error=(code, message))
        return
    # 20 s, 1 min, 3 min, 9 min, with some spread so that jobs do not all return at once.
    wait = RETRY_BASE * 3 ** (job.attempts - 1) * random.uniform(0.8, 1.2)  # noqa: S311
    _update(job, status=Job.Status.QUEUED, due_at=timezone.now() + wait)


def _update(job: Job, **changes: Any) -> None:
    """Change a job only if this attempt still owns it.

    A worker that was thought dead but comes back must not overwrite a newer attempt.
    """
    owned = Q(pk=job.pk, status=Job.Status.RUNNING, attempts=job.attempts)
    if not Job.objects.filter(owned).update(**changes):
        logger.warning("Job %s was taken over by another attempt", job.pk)
