import uuid

from django.db import models

from apps.jobs.models import Job
from apps.projects.models import Project


class Generation(models.Model):
    """One time that the AI built or changed a website, and what it took."""

    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    project = models.ForeignKey(
        Project,
        on_delete=models.CASCADE,
        related_name="generations",
        db_index=False,  # Covered by the index below.
    )
    job = models.OneToOneField(Job, on_delete=models.CASCADE, related_name="generation")
    instruction = models.TextField(
        max_length=2000, blank=True, help_text="What to change. Empty if it built a new website."
    )
    provider = models.CharField(max_length=30, blank=True)
    model = models.CharField(max_length=100, blank=True)
    requests = models.PositiveSmallIntegerField(default=0)
    input_tokens = models.PositiveIntegerField(default=0)
    output_tokens = models.PositiveIntegerField(default=0)
    summary = models.CharField(max_length=300, blank=True)
    # Set together with saving the files, so that a job that runs twice saves them once.
    result = models.JSONField(null=True)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["-created_at", "-id"]
        indexes = [models.Index(fields=["project", "-created_at"], name="generation_recent")]

    def __str__(self) -> str:
        return f"Generation {self.pk}"
