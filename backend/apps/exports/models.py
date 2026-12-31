import uuid

from django.db import models

from apps.jobs.models import Job
from apps.projects.models import Project


class Export(models.Model):
    """A website as a ZIP file in Supabase Storage. A project keeps its latest one only."""

    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    project = models.ForeignKey(
        Project,
        on_delete=models.CASCADE,
        related_name="exports",
        db_index=False,  # Covered by the index below.
    )
    job = models.OneToOneField(Job, on_delete=models.CASCADE, related_name="export")
    # Saved before the upload, so that no archive is ever forgotten.
    storage_key = models.CharField(max_length=200, blank=True)
    # The rest is empty until the archive is finished and checked.
    fingerprint = models.CharField(max_length=64, blank=True, help_text="Which files are in it.")
    name = models.CharField(max_length=100, blank=True)
    files = models.PositiveIntegerField(default=0)
    size = models.PositiveIntegerField(default=0, help_text="In bytes.")
    sha256 = models.CharField(max_length=64, blank=True)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["-created_at", "-id"]
        indexes = [models.Index(fields=["project", "-created_at"], name="export_recent")]

    def __str__(self) -> str:
        return self.name or f"Export {self.pk}"
