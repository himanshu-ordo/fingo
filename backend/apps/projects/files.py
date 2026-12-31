"""Everything that changes a project's files goes through here.

Each change locks the project, so checks such as "is this path free" stay true until the change
is saved, even when two requests arrive together.
"""

import hashlib
import logging
from collections.abc import Iterable, Sequence
from dataclasses import asdict, dataclass
from typing import Any
from uuid import UUID

from django.conf import settings
from django.core.files.uploadedfile import UploadedFile
from django.db import transaction
from django.db.models import QuerySet
from rest_framework.exceptions import ValidationError
from rest_framework.generics import get_object_or_404

from apps.core import storage
from apps.core.api import Conflict, ServiceUnavailable
from apps.jobs import service as jobs
from apps.projects import paths
from apps.projects.models import Project, ProjectFile, SnapshotFile

logger = logging.getLogger(__name__)


def create_text(project: Project, path: str, content: str) -> ProjectFile:
    content_type = paths.TEXT_TYPES.get(paths.extension_of(path))
    if not content_type:
        raise ValidationError({"path": ["Upload this type of file instead of typing it."]})
    file = ProjectFile(
        project=project,
        path=path,
        content=content,
        content_type=content_type,
        size=_text_size(content),
    )
    with transaction.atomic():
        lock(project)
        _check_room(project, path)
        file.save(force_insert=True)
    return file


@dataclass(frozen=True)
class FileState:
    path: str
    content_type: str
    size: int
    content: str = ""
    storage_key: str = ""


def change_many(
    project: Project,
    texts: dict[str, str],
    deleted: Sequence[str],
    seen: dict[str, tuple[UUID, int]],
) -> None:
    """Replace, add and delete text files, or do nothing at all.

    `seen` has the ID and version of every file that the change is based on. If any file that it
    touches is not the same any more, someone else's work would be lost, so nothing is changed.
    """
    with transaction.atomic():
        lock(project)
        current = {
            path: (pk, version)
            for path, pk, version in project.files.values_list("path", "pk", "version")
        }
        left = [path for path in current if path not in deleted]
        if any(current.get(path) != seen.get(path) for path in [*texts, *deleted]) or any(
            paths.find_clash(path, left) for path in texts if path not in current
        ):
            raise Conflict("These files were changed meanwhile.", code="version_conflict")
        if len({*left, *texts}) > paths.MAX_FILES:
            raise ValidationError(
                {"path": [f"A project can have {paths.MAX_FILES} files at most."]}
            )
        states = [
            FileState(path, _content_type(path), _text_size(content), content)
            for path, content in texts.items()
        ]
        write_states(project, states, deleted)


def write_states(project: Project, states: Sequence[FileState], deleted: Sequence[str]) -> None:
    """The project must be locked and the change must have been checked."""
    project.files.filter(path__in=deleted).delete()
    current = {file.path: file for file in project.files.defer("content")}
    new = []
    for state in states:
        file = current.get(state.path)
        if not file:
            new.append(ProjectFile(project=project, **asdict(state)))
            continue
        for name, value in asdict(state).items():
            setattr(file, name, value)
        file.version += 1
        file.save()
    ProjectFile.objects.bulk_create(new)


def create_from_upload(project: Project, path: str, upload: UploadedFile) -> ProjectFile:
    extension = paths.extension_of(path)
    if extension in paths.TEXT_TYPES:
        if upload.size > paths.MAX_TEXT_BYTES:
            raise ValidationError({"file": [_too_large(paths.MAX_TEXT_BYTES)]})
        try:
            content = upload.read().decode("utf-8-sig")
        except UnicodeDecodeError as exc:
            raise ValidationError({"file": ["Save this file as UTF-8 text first."]}) from exc
        if "\0" in content:
            raise ValidationError({"file": ["This is not a text file."]})
        return create_text(project, path, content)

    asset = paths.ASSET_TYPES[extension]
    if upload.size > paths.MAX_ASSET_BYTES:
        raise ValidationError({"file": [_too_large(paths.MAX_ASSET_BYTES)]})
    if not asset.signature.match(upload.read(paths.SIGNATURE_BYTES)):
        raise ValidationError({"file": [f"This is not a real .{extension} file."]})

    file = ProjectFile(
        project=project, path=path, content_type=asset.content_type, size=upload.size
    )
    # The name in storage never changes, so renaming a file does not move it.
    file.storage_key = f"{project.pk}/{file.pk}"
    _check_room(project, path, file.size)  # Before the slow part. Checked again when saving.
    try:
        storage.upload(file.storage_key, upload, file.size, file.content_type)
    except storage.StorageError as exc:
        logger.exception("Upload failed")
        raise ServiceUnavailable("Uploads do not work right now. Try again shortly.") from exc
    try:
        with transaction.atomic():
            lock(project)
            _check_room(project, path, file.size)
            file.save(force_insert=True)
    except Exception:
        delete_from_storage([file.storage_key])
        raise
    return file


def update(
    project: Project,
    file_id: UUID,
    *,
    version: int,
    path: str | None = None,
    content: str | None = None,
) -> ProjectFile:
    with transaction.atomic():
        lock(project)
        file = get_object_or_404(project.files, pk=file_id)
        if file.version != version:
            raise Conflict("This file was changed somewhere else.", code="version_conflict")
        if path is not None and path != file.path:
            _check_same_type(file, path)
            _check_clash(project, path, ignore=file)
            file.path = path
            file.content_type = _content_type(path)
        if content is not None:
            if file.is_asset:
                raise ValidationError({"content": ["This file has no text to edit."]})
            file.content = content
            file.size = _text_size(content)
        file.version += 1
        file.save()
    return file


def delete(project: Project, file_id: UUID) -> None:
    with transaction.atomic():
        lock(project)
        file = get_object_or_404(project.files, pk=file_id)
        file.delete()
        if file.is_asset:
            release(project, [file.storage_key])


def delete_project(project: Project) -> None:
    with transaction.atomic():
        lock(project)
        keys = _stored(project.files.all()).union(
            _stored(SnapshotFile.objects.filter(snapshot__project=project))
        )
        keys = [key for key, _ in keys]
        keys += [key for run in project.test_runs.all() for key in run.pictures]
        keys += [one.storage_key for one in project.exports.all() if one.storage_key]
        project_id = str(project.pk)
        project.delete()
        delete_from_storage(keys)
        if settings.EXECUTION_SERVICE_URL:
            jobs.enqueue("preview.close", {"project_id": project_id})


def fingerprint(project: Project) -> str:
    """Different as soon as any file is."""
    return fingerprint_of(project.files.only("path", "version"))


def fingerprint_of(rows: Iterable[ProjectFile]) -> str:
    lines = sorted(f"{row.path} {row.pk} {row.version}" for row in rows)
    return hashlib.sha256("\n".join(lines).encode()).hexdigest()


def release(project: Project, keys: Sequence[str]) -> None:
    """Delete assets from storage, except those that the project or a snapshot still uses."""
    used = {
        *project.files.filter(storage_key__in=keys).values_list("storage_key", flat=True),
        *SnapshotFile.objects.filter(snapshot__project=project, storage_key__in=keys).values_list(
            "storage_key", flat=True
        ),
    }
    delete_from_storage(sorted(set(keys) - used))


def delete_from_storage(keys: Sequence[str]) -> None:
    """Part of the surrounding transaction: a rollback keeps the files, and a commit is sure
    to remove them, even if storage is down at that moment."""
    if keys:
        jobs.enqueue("storage.delete", {"keys": list(keys)})


def lock(project: Project) -> None:
    """Wait for other changes to this project, and hold them off until the transaction ends."""
    get_object_or_404(Project.objects.select_for_update(no_key=True), pk=project.pk)


def _check_room(project: Project, path: str, asset_size: int = 0) -> None:
    _check_clash(project, path)
    if project.files.count() >= paths.MAX_FILES:
        raise ValidationError({"path": [f"A project can have {paths.MAX_FILES} files at most."]})
    if asset_size:
        # An asset takes room once, no matter how many versions have it.
        stored = _stored(ProjectFile.objects.filter(project__owner=project.owner_id)).union(
            _stored(SnapshotFile.objects.filter(snapshot__project__owner=project.owner_id))
        )
        used = sum(size for _, size in stored)
        if used + asset_size > paths.MAX_OWNER_ASSET_BYTES:
            limit = paths.MAX_OWNER_ASSET_BYTES // (1024 * 1024)
            message = (
                f"Your images and videos can take {limit} MB in total. "
                "Delete some first, and the versions that have them."
            )
            raise ValidationError({"file": [message]})


def _stored(rows: QuerySet[Any]) -> QuerySet[Any, tuple[str, int]]:
    return rows.exclude(storage_key="").order_by().values_list("storage_key", "size")


def _check_clash(project: Project, path: str, ignore: ProjectFile | None = None) -> None:
    others = project.files.exclude(pk=ignore.pk) if ignore else project.files
    clash = paths.find_clash(path, list(others.values_list("path", flat=True)))
    if clash:
        same = clash.lower() == path.lower()
        message = f"{clash} already exists." if same else f"This does not fit next to {clash}."
        raise ValidationError({"path": [message]})


def _check_same_type(file: ProjectFile, path: str) -> None:
    """A text file may become another text type. The bytes of an asset cannot change."""
    extension = paths.extension_of(path)
    allowed = _content_type(path) == file.content_type if file.is_asset else True
    if not allowed or (extension in paths.ASSET_TYPES) != file.is_asset:
        old = paths.extension_of(file.path)
        raise ValidationError({"path": [f"A .{old} file cannot become a .{extension} file."]})


def _content_type(path: str) -> str:
    extension = paths.extension_of(path)
    asset = paths.ASSET_TYPES.get(extension)
    return asset.content_type if asset else paths.TEXT_TYPES[extension]


def _text_size(content: str) -> int:
    size = len(content.encode())
    if size > paths.MAX_TEXT_BYTES:
        raise ValidationError({"content": [_too_large(paths.MAX_TEXT_BYTES)]})
    return size


def _too_large(limit: int) -> str:
    text = f"{limit // (1024 * 1024)} MB" if limit >= 1024 * 1024 else f"{limit // 1024} KB"
    return f"This file is too large. The limit is {text}."
