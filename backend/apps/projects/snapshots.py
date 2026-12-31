"""Versions of a whole project: unchangeable copies of all its files.

The files that people edit are the working copy. A snapshot is taken when they ask for one, when
the AI is done, and before anything that replaces files. So there is always a way back.
"""

import hashlib
import json
from collections.abc import Collection
from uuid import UUID

from django.db import transaction
from django.db.models import Case, CharField, Exists, Func, Max, OuterRef, Sum, Value, When
from rest_framework.exceptions import ValidationError
from rest_framework.generics import get_object_or_404

from apps.projects.files import FileState, lock, release, write_states
from apps.projects.models import Project, Snapshot, SnapshotFile, SnapshotText

MAX_SNAPSHOTS = 30
MAX_TEXT_BYTES = 20 * 1024 * 1024  # Of all snapshots of one project together.


class _Sha256(Func):
    """Calculated by the database, so that the texts do not have to travel."""

    template = "encode(sha256(convert_to(%(expressions)s, 'UTF8')), 'hex')"
    output_field = CharField()


def take(
    project: Project, kind: Snapshot.Kind, note: str = "", keep: UUID | None = None
) -> Snapshot:
    """Return the snapshot of the current files, which may exist already.

    `keep` is a snapshot that must not be removed to make room.
    """
    with transaction.atomic():
        lock(project)
        files = _working_files(project)
        digest = _digest(files)
        if same := project.snapshots.filter(digest=digest).first():
            return same
        snapshot = Snapshot.objects.create(
            project=project,
            number=(project.snapshots.aggregate(last=Max("number"))["last"] or 0) + 1,
            kind=kind,
            note=note[:300],
            digest=digest,
        )
        texts = _save_texts(project, {what for path, what, key in files if not key})
        SnapshotFile.objects.bulk_create(
            SnapshotFile(
                snapshot=snapshot,
                path=file.path,
                content_type=file.content_type,
                size=file.size,
                text_id=None if file.is_asset else texts[file.digest],
                storage_key=file.storage_key,
            )
            for file in project.files.defer("content").annotate(digest=_Sha256("content"))
        )
        _make_room(project, {snapshot.pk, keep})
        return snapshot


def save(project: Project) -> Snapshot:
    """The user asks for a version."""
    if not project.files.exists():
        raise ValidationError({"files": ["There are no files to save yet."]})
    return take(project, Snapshot.Kind.SAVED)


def restore(project: Project, snapshot_id: UUID) -> Snapshot:
    """Make the working copy the same as a snapshot. What was there before becomes one, too."""
    with transaction.atomic():
        lock(project)
        snapshot = get_object_or_404(project.snapshots, pk=snapshot_id)
        take(project, Snapshot.Kind.BEFORE_RESTORE, keep=snapshot.pk)
        difference = compare(project, snapshot)
        wanted = snapshot.files.select_related("text").filter(
            path__in=[*difference["added"], *difference["changed"]]
        )
        states = [
            FileState(
                path=file.path,
                content_type=file.content_type,
                size=file.size,
                content=file.text.content if file.text else "",
                storage_key=file.storage_key,
            )
            for file in wanted
        ]
        # Files that are the same already keep their version, so open editors are not disturbed.
        write_states(project, states, difference["removed"])
        return snapshot


def delete(project: Project, snapshot_id: UUID) -> None:
    with transaction.atomic():
        lock(project)
        _delete(project, get_object_or_404(project.snapshots, pk=snapshot_id))


def compare(project: Project, snapshot: Snapshot) -> dict[str, list[str]]:
    """What going back to this snapshot would do to the files."""
    now = {path: what for path, what, _ in _working_files(project)}
    then = {
        path: digest or key
        for path, digest, key in snapshot.files.values_list("path", "text__digest", "storage_key")
    }
    return {
        "added": sorted(then.keys() - now.keys()),
        "changed": sorted(path for path in then.keys() & now.keys() if then[path] != now[path]),
        "removed": sorted(now.keys() - then.keys()),
    }


def current_digest(project: Project) -> str:
    return _digest(_working_files(project))


def _working_files(project: Project) -> list[tuple[str, str, str]]:
    """Path, what is in it, and the storage key if it is an asset."""
    what = Case(
        When(storage_key="", then=_Sha256("content")),
        default="storage_key",
        output_field=CharField(),
    )
    return list(
        project.files.order_by().annotate(what=what).values_list("path", "what", "storage_key")
    )


def _digest(files: list[tuple[str, str, str]]) -> str:
    return hashlib.sha256(json.dumps(sorted(files)).encode()).hexdigest()


def _save_texts(project: Project, digests: Collection[str]) -> dict[str, int]:
    """The ID of each text. Those that no earlier snapshot has are copied from the files."""
    known = project.snapshot_texts.filter(digest__in=digests).values_list("digest", "pk")
    texts = dict(known)
    if missing := set(digests) - texts.keys():
        contents = dict(
            project.files.filter(storage_key="")
            .annotate(digest=_Sha256("content"))
            .filter(digest__in=missing)
            .values_list("digest", "content")
        )
        made = SnapshotText.objects.bulk_create(
            SnapshotText(project=project, digest=digest, content=text, size=len(text.encode()))
            for digest, text in contents.items()
        )
        texts.update({text.digest: text.pk for text in made})
    return texts


def _make_room(project: Project, keep: Collection[UUID | None]) -> None:
    """Remove the oldest snapshots, and those that the user asked for last."""
    asked = Case(When(kind=Snapshot.Kind.SAVED, then=Value(1)), default=Value(0))
    # The one before the newest is the way back from what just happened.
    newest = list(project.snapshots.values_list("pk", flat=True)[:2])
    old = list(
        project.snapshots.exclude(pk__in={*newest, *keep} - {None}).order_by(asked, "number")
    )
    while old and (
        project.snapshots.count() > MAX_SNAPSHOTS
        or project.snapshot_texts.aggregate(total=Sum("size", default=0))["total"] > MAX_TEXT_BYTES
    ):
        _delete(project, old.pop(0))


def _delete(project: Project, snapshot: Snapshot) -> None:
    assets = snapshot.files.exclude(storage_key="")
    keys = list(assets.values_list("storage_key", flat=True))
    snapshot.delete()
    project.snapshot_texts.filter(
        ~Exists(SnapshotFile.objects.filter(text=OuterRef("pk")))
    ).delete()
    release(project, keys)
