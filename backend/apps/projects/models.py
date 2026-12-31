import uuid

from django.conf import settings
from django.db import models
from django.db.models import Q
from django.db.models.functions import Lower


class Project(models.Model):
    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    owner = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.CASCADE,
        related_name="projects",
        db_index=False,  # Covered by the index below.
    )
    name = models.CharField(max_length=80)
    goal = models.TextField(max_length=4000, help_text="What the user asked FINGO to build.")
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ["-created_at", "-id"]
        indexes = [
            models.Index(fields=["owner", "-created_at", "-id"], name="project_owner_recent")
        ]

    def __str__(self) -> str:
        return self.name


class ProjectFile(models.Model):
    """One file of a project. Folders exist only as part of paths.

    Text is stored here. Images and other assets are stored in Supabase Storage, and
    `storage_key` says where. A file is never both.
    """

    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    project = models.ForeignKey(
        Project,
        on_delete=models.CASCADE,
        related_name="files",
        db_index=False,  # Covered by the unique constraint below.
    )
    path = models.CharField(max_length=200)
    content = models.TextField(blank=True)
    storage_key = models.CharField(max_length=200, blank=True)
    content_type = models.CharField(max_length=60)
    size = models.PositiveIntegerField(help_text="In bytes.")
    # Goes up with every change, so nobody overwrites a change that they have not seen.
    version = models.PositiveIntegerField(default=1)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ["path"]
        constraints = [
            models.UniqueConstraint("project", Lower("path"), name="project_file_path_unique"),
            models.CheckConstraint(
                condition=Q(storage_key="") | Q(content=""), name="project_file_one_place"
            ),
        ]

    def __str__(self) -> str:
        return self.path

    @property
    def is_asset(self) -> bool:
        return bool(self.storage_key)
