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


class SnapshotText(models.Model):
    """The text of a file in one or more snapshots. Files that stay the same share it."""

    project = models.ForeignKey(
        Project, on_delete=models.CASCADE, related_name="snapshot_texts", db_index=False
    )
    digest = models.CharField(max_length=64)
    content = models.TextField(blank=True)
    size = models.PositiveIntegerField(help_text="In bytes.")

    class Meta:
        constraints = [
            models.UniqueConstraint(fields=["project", "digest"], name="snapshot_text_unique")
        ]

    def __str__(self) -> str:
        return self.digest


class Snapshot(models.Model):
    """All files of a project at one moment. Never changed after it is made."""

    class Kind(models.TextChoices):
        SAVED = "saved", "Saved by the user"
        BUILT = "built", "Built by the AI"
        BEFORE_CHANGE = "before_change", "Before a change by the AI"
        CHANGED = "changed", "Changed by the AI"
        BEFORE_RESTORE = "before_restore", "Before going back to another version"

    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    project = models.ForeignKey(
        Project, on_delete=models.CASCADE, related_name="snapshots", db_index=False
    )
    number = models.PositiveIntegerField()
    kind = models.CharField(max_length=20, choices=Kind.choices)
    note = models.CharField(max_length=300, blank=True)
    # Two snapshots with the same files would be the same, so there is only ever one.
    digest = models.CharField(max_length=64)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["-number"]
        constraints = [
            models.UniqueConstraint(fields=["project", "number"], name="snapshot_number_unique"),
            models.UniqueConstraint(fields=["project", "digest"], name="snapshot_state_unique"),
        ]

    def __str__(self) -> str:
        return f"Version {self.number}"


class SnapshotFile(models.Model):
    snapshot = models.ForeignKey(
        Snapshot, on_delete=models.CASCADE, related_name="files", db_index=False
    )
    path = models.CharField(max_length=200)
    content_type = models.CharField(max_length=60)
    size = models.PositiveIntegerField(help_text="In bytes.")
    # One of these two, as in ProjectFile. A stored asset is kept while any snapshot has it.
    text = models.ForeignKey(SnapshotText, on_delete=models.RESTRICT, null=True)
    storage_key = models.CharField(max_length=200, blank=True)

    class Meta:
        ordering = ["path"]
        constraints = [
            models.UniqueConstraint(fields=["snapshot", "path"], name="snapshot_file_unique"),
            models.CheckConstraint(
                condition=Q(text__isnull=False, storage_key="")
                | (Q(text__isnull=True) & ~Q(storage_key="")),
                name="snapshot_file_one_place",
            ),
        ]

    def __str__(self) -> str:
        return self.path
