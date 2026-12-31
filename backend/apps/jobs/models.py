import uuid

from django.conf import settings
from django.db import models
from django.db.models import Q


class Job(models.Model):
    """One piece of background work, from the request for it to its result.

    This table is also the outbox. A job is saved in the same transaction as the change that
    needs it, and only then handed to Celery. `due_at` says when a job needs attention next:
    to be sent, to be tried again, or to be rescued because its worker disappeared. Redis can
    therefore lose everything without losing work.
    """

    class Status(models.TextChoices):
        QUEUED = "queued"
        RUNNING = "running"
        SUCCEEDED = "succeeded"
        FAILED = "failed"

    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    kind = models.CharField(max_length=60)
    owner = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.CASCADE,
        related_name="jobs",
        null=True,
        help_text="Empty for housekeeping that no user asked for.",
    )
    payload = models.JSONField(default=dict)
    status = models.CharField(max_length=10, choices=Status, default=Status.QUEUED)
    result = models.JSONField(null=True)
    progress = models.JSONField(null=True, help_text="What it is doing now, for the user.")
    error_code = models.CharField(max_length=60, blank=True)
    error_message = models.CharField(max_length=300, blank=True, help_text="Written for the user.")
    attempts = models.PositiveSmallIntegerField(default=0)
    # The same for a request and all the work that follows from it. Every log line has it.
    correlation_id = models.UUIDField(default=uuid.uuid4)
    idempotency_key = models.CharField(max_length=100, blank=True)
    due_at = models.DateTimeField(null=True, help_text="Empty once the job is finished.")
    created_at = models.DateTimeField(auto_now_add=True)
    started_at = models.DateTimeField(null=True)
    finished_at = models.DateTimeField(null=True)

    class Meta:
        ordering = ["-created_at", "-id"]
        constraints = [
            models.UniqueConstraint(
                fields=["owner", "idempotency_key"],
                condition=~Q(idempotency_key=""),
                nulls_distinct=False,
                name="job_idempotency_key_unique",
            ),
            # Unfinished work always has a next moment of attention, so none can be forgotten.
            models.CheckConstraint(
                condition=Q(status__in=["queued", "running"], due_at__isnull=False)
                | Q(status__in=["succeeded", "failed"], due_at__isnull=True),
                name="job_due_until_finished",
            ),
        ]
        indexes = [
            models.Index(fields=["due_at"], condition=Q(due_at__isnull=False), name="job_due")
        ]

    def __str__(self) -> str:
        return f"{self.kind} {self.pk}"
