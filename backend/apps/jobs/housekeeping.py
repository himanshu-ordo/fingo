"""Throws away what nobody needs any more, and shows that the worker is alive."""

import logging
from datetime import timedelta
from pathlib import Path

from celery import shared_task
from django.conf import settings
from django.contrib.sessions.models import Session
from django.utils import timezone

from apps.jobs.models import Job

logger = logging.getLogger(__name__)

KEEP_FINISHED = timedelta(days=30)
BATCH = 1000


@shared_task(name="jobs.clean")
def clean() -> dict[str, int]:
    """Once a day. Work that is not finished is never touched."""
    now = timezone.now()
    # What the AI did stays, because the project page lists it. So do the latest test and export.
    old = Job.objects.filter(
        due_at__isnull=True,
        finished_at__lt=now - KEEP_FINISHED,
        generation=None,
        test_run=None,
        export=None,
    )
    jobs, _ = Job.objects.filter(pk__in=list(old.values_list("pk", flat=True)[:BATCH])).delete()
    sessions, _ = Session.objects.filter(expire_date__lt=now).delete()
    day = Job.objects.filter(finished_at__gt=now - timedelta(days=1))
    done, failed = (
        day.filter(status=status).count() for status in (Job.Status.SUCCEEDED, Job.Status.FAILED)
    )
    level = logging.WARNING if failed else logging.INFO
    logger.log(level, "In the last day, %s jobs succeeded and %s failed", done, failed)
    logger.info("Deleted %s old jobs and %s old sessions", jobs, sessions)
    return {"jobs": jobs, "sessions": sessions}


def sign_of_life() -> None:
    """`start-worker` restarts everything when this file gets too old."""
    if settings.WORKER_ALIVE_FILE:
        Path(settings.WORKER_ALIVE_FILE).touch()
