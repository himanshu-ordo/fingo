import uuid

from django.db import models

from apps.jobs.models import Job
from apps.projects.models import Project


class TestRun(models.Model):
    """One test of a website in a real browser. A project keeps its latest report only."""

    __test__ = False  # Not something for pytest to collect.

    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    project = models.ForeignKey(
        Project,
        on_delete=models.CASCADE,
        related_name="test_runs",
        db_index=False,  # Covered by the index below.
    )
    job = models.OneToOneField(Job, on_delete=models.CASCADE, related_name="test_run")
    # Which files were tested, to tell the user when the report is about older ones.
    fingerprint = models.CharField(max_length=64, blank=True)
    report = models.JSONField(null=True)
    # Keys in Supabase Storage. Saved before the upload, so that no picture is ever forgotten.
    pictures = models.JSONField(default=list)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["-created_at", "-id"]
        indexes = [models.Index(fields=["project", "-created_at"], name="test_run_recent")]

    def __str__(self) -> str:
        return f"Test {self.pk}"
