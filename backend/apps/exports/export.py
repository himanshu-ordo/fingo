"""Packs a website into a ZIP file: collect the files, pack, check, store.

The files are the same as in the project, byte for byte.
"""

import hashlib
import logging
import re
import tempfile
import zipfile
from datetime import datetime
from typing import IO, Any

from django.db import transaction
from django.http import Http404
from django.utils.text import slugify

from apps.accounts.models import User
from apps.core import storage
from apps.core.api import Conflict
from apps.exports.models import Export
from apps.jobs import service as jobs
from apps.jobs.models import Job
from apps.jobs.registry import JobFailed
from apps.projects import files
from apps.projects.models import Project, ProjectFile

logger = logging.getLogger(__name__)

KIND = "project.export"
# What Supabase takes on its free plan. The bucket has the same limit, see connect_storage.py.
MAX_ZIP_BYTES = 50 * 1024 * 1024
TOO_LARGE = "A download can have 50 MB at most. Use smaller images or videos."
# Links such as "/css/style.css", and script modules. Browsers follow neither from a folder.
_NEEDS_SERVER = re.compile(
    r"""\s(?:href|src|poster)\s{0,10}+=\s{0,10}+["']?/(?!/)|<script\s[^>]{0,500}?type\s{0,10}+=\s{0,10}+["']?module""",
    re.IGNORECASE,
)
_NEEDS_SERVER_CSS = re.compile(r"""url\(\s{0,10}+["']?/(?!/)""", re.IGNORECASE)


class BrokenArchive(Exception):
    """The archive does not have what it should. Nobody gets it."""


def start(project: Project, owner: User, idempotency_key: str = "") -> Job:
    """Queue an export. If there is one of these very files, or one on its way, return that."""
    with transaction.atomic():
        files.lock(project)
        seen = idempotency_key and owner.jobs.filter(idempotency_key=idempotency_key).exists()
        if not seen:
            sizes = list(project.files.values_list("size", "storage_key"))
            if not sizes:
                raise Conflict("There are no files to download yet.", code="no_files")
            # Images and videos do not get smaller in a ZIP file.
            if sum(size for size, key in sizes if key) > MAX_ZIP_BYTES:
                raise Conflict(TOO_LARGE, code="too_large")
            latest = project.exports.select_related("job").first()
            if latest and (
                latest.job.status in (Job.Status.QUEUED, Job.Status.RUNNING)
                or (
                    latest.job.status == Job.Status.SUCCEEDED
                    and latest.fingerprint == files.fingerprint(project)
                )
            ):
                return latest.job
        payload = {"project_id": str(project.pk)}
        job = jobs.enqueue(KIND, payload, owner=owner, idempotency_key=idempotency_key)
        Export.objects.get_or_create(job=job, defaults={"project": project})
        return job


def run(job: Job) -> dict[str, Any]:
    export = Export.objects.select_related("project").filter(job=job).first()
    if not export:
        raise _gone()
    project = export.project
    rows = list(project.files.order_by("path"))
    if not rows:
        raise JobFailed("no_files", "There are no files to download any more.")
    # On disk, so that a website with videos is never in memory as a whole.
    with tempfile.TemporaryFile() as archive:
        pack(rows, archive)
        size = archive.tell()
        if size > MAX_ZIP_BYTES:
            raise JobFailed("too_large", TOO_LARGE)
        check(rows, archive)
        archive.seek(0)
        digest = hashlib.file_digest(archive, "sha256").hexdigest()

        export.storage_key = f"exports/{project.pk}/{export.pk}.zip"
        if not Export.objects.filter(pk=export.pk).update(storage_key=export.storage_key):
            raise _gone()
        storage.upload(export.storage_key, archive, size, "application/zip", replace=True)

    export.fingerprint = files.fingerprint_of(rows)
    export.name = f"{slugify(project.name)[:60].strip('-_') or 'website'}.zip"
    export.files, export.size, export.sha256 = len(rows), size, digest
    _save(export)
    return {
        "export_id": str(export.pk),
        "name": export.name,
        "files": export.files,
        "size": size,
        "needs_server": any(needs_server(row) for row in rows),
    }


def pack(rows: list[ProjectFile], archive: IO[bytes]) -> None:
    with zipfile.ZipFile(archive, "w") as target:
        for row in rows:
            info = zipfile.ZipInfo(row.path, _zip_time(row.updated_at))
            info.external_attr = 0o644 << 16  # Everyone may read it, and nobody can run it.
            # Images and videos are compressed already.
            info.compress_type = zipfile.ZIP_STORED if row.is_asset else zipfile.ZIP_DEFLATED
            info.file_size = row.size
            with target.open(info, "w") as entry:
                if row.is_asset:
                    storage.download(row.storage_key, entry)
                else:
                    entry.write(row.content.encode())


def check(rows: list[ProjectFile], archive: IO[bytes]) -> None:
    """Opens the finished archive as anyone would, and compares it with the project."""
    try:
        with zipfile.ZipFile(archive) as source:
            if (broken := source.testzip()) is not None:
                raise BrokenArchive(f"{broken} is damaged.")
            packed = {info.filename: info.file_size for info in source.infolist()}
            if packed != {row.path: row.size for row in rows}:
                raise BrokenArchive("It has other files than the project.")
            for row in rows:
                if not row.is_asset and source.read(row.path) != row.content.encode():
                    raise BrokenArchive(f"{row.path} is different.")
    except zipfile.BadZipFile as exc:
        raise BrokenArchive("It cannot be opened.") from exc


def needs_server(row: ProjectFile) -> bool:
    """Whether this file works on a web server, but not when it is opened from a folder."""
    pattern = {"text/html": _NEEDS_SERVER, "text/css": _NEEDS_SERVER_CSS}.get(row.content_type)
    return bool(pattern and pattern.search(row.content))


def _zip_time(when: datetime) -> tuple[int, int, int, int, int, int]:
    return (when.year, when.month, when.day, when.hour, when.minute, when.second)


def _save(export: Export) -> None:
    """Takes the place of the export before."""
    try:
        with transaction.atomic():
            files.lock(export.project)
            export.save(update_fields=["fingerprint", "name", "files", "size", "sha256"])
            old = export.project.exports.filter(created_at__lt=export.created_at)
            files.delete_from_storage([one.storage_key for one in old if one.storage_key])
            old.delete()
    except Http404:
        # Deleted while we were packing. The archive may have come after the clean-up.
        files.delete_from_storage([export.storage_key])
        raise _gone() from None


def _gone() -> JobFailed:
    return JobFailed("project_deleted", "This project was deleted.")
