"""Tests a website: first its files, then in a real browser, and makes one report of both.

The browser runs in the execution service, never here.
"""

import base64
import binascii
import hashlib
import io
import logging
import posixpath
from typing import Any

from django.conf import settings
from django.db import transaction
from django.http import Http404

from apps.accounts.models import User
from apps.core import execution_client, storage
from apps.core.api import Conflict
from apps.jobs import service as jobs
from apps.jobs.models import Job
from apps.jobs.registry import JobFailed
from apps.projects import files, previews
from apps.projects.check import find_problems
from apps.projects.models import Project
from apps.testing.models import TestRun

logger = logging.getLogger(__name__)

KIND = "website.test"
# In the order in which the report shows them. The browser does all but the first.
CHECKS = ("files", "loading", "scripts", "phone", "controls")
MAX_PICTURE_BYTES = 2 * 1024 * 1024
GONE = JobFailed("project_deleted", "This project was deleted.")


def start(project: Project, owner: User, idempotency_key: str = "") -> Job:
    """Queue a test, or return the one that is already on its way."""
    with transaction.atomic():
        files.lock(project)
        seen = idempotency_key and owner.jobs.filter(idempotency_key=idempotency_key).exists()
        if not seen:
            if not project.files.exists():
                raise Conflict("There are no files to test yet.", code="no_files")
            unfinished = [Job.Status.QUEUED, Job.Status.RUNNING]
            running = project.test_runs.filter(job__status__in=unfinished).first()
            if running:
                return running.job
        payload = {"project_id": str(project.pk)}
        job = jobs.enqueue(KIND, payload, owner=owner, idempotency_key=idempotency_key)
        TestRun.objects.get_or_create(job=job, defaults={"project": project})
        return job


def run(job: Job) -> dict[str, Any]:
    test = TestRun.objects.select_related("project").filter(job=job).first()
    if not test:
        raise GONE
    project = test.project
    jobs.report(job, _progress("files", "Reading the files"))
    tested = fingerprint(project)
    texts = dict(project.files.values_list("path", "content"))
    problems = [
        {**one, "check": "files", "level": "problem", "page": None} for one in find_problems(texts)
    ]
    seen: dict[str, Any] = {"pages": [], "problems": [], "tried": 0, "skipped": []}
    if "index.html" in texts:
        jobs.report(job, _progress("browser", "Opening the pages in a browser"))
        try:
            seen = execution_client.test_website(previews.files_to_show(project))
        except Conflict as exc:
            raise JobFailed(str(exc.get_codes()), str(exc.detail)) from exc
        problems += [one for one in seen["problems"] if not _is_known(one, problems)]

    jobs.report(job, _progress("saving", "Saving the report"))
    pages, pictures = _pictures(test, seen["pages"])
    report = {
        "passed": all(one["level"] == "hint" for one in problems),
        "checks": [
            {
                "name": name,
                # Without a start page there was nothing to open.
                "done": name == "files" or bool(seen["pages"]),
                "problems": [_without_check(one) for one in problems if one["check"] == name],
            }
            for name in CHECKS
        ],
        "pages": _store(test, pages, pictures),
        "tried": seen["tried"],
        "skipped": seen["skipped"],
    }
    _save(test, report, tested)
    return {"passed": report["passed"]}


def fingerprint(project: Project) -> str:
    rows = project.files.order_by("path").values_list("path", "pk", "version")
    return hashlib.sha256("\n".join(f"{p} {pk} {v}" for p, pk, v in rows).encode()).hexdigest()


def _progress(stage: str, line: str) -> dict[str, Any]:
    return {"stage": stage, "line": line, "seconds": {}}


def _without_check(problem: dict[str, Any]) -> dict[str, Any]:
    return {key: value for key, value in problem.items() if key != "check"}


def _is_known(problem: dict[str, Any], known: list[dict[str, Any]]) -> bool:
    """A file that is missing was already found by reading. Then we also know who asks for it."""
    path = problem["path"]
    if problem["check"] != "loading" or not path or not problem["message"].startswith(path):
        return False
    links = [one["message"].partition(" does not exist.") for one in known]
    return any(
        end and posixpath.normpath(link.partition("?")[0]).lstrip("./") in path
        for link, end, _ in links
    )


def _pictures(
    test: TestRun, visits: list[dict[str, Any]]
) -> tuple[list[dict[str, Any]], dict[str, bytes]]:
    """Gives every picture a name. The same when the job runs twice, so none is left over."""
    pages, pictures = [], {}
    for number, visit in enumerate(visits, 1):
        keys = {}
        for size, text in visit["pictures"].items():
            try:
                content = base64.b64decode(text, validate=True)
            except binascii.Error:
                continue
            if content.startswith(b"\xff\xd8\xff") and len(content) <= MAX_PICTURE_BYTES:
                keys[size] = f"tests/{test.project_id}/{test.pk}/{number}-{size}.jpg"
                pictures[keys[size]] = content
        pages.append({"page": visit["page"], "title": visit["title"], "pictures": keys})
    return pages, pictures


def _store(
    test: TestRun, pages: list[dict[str, Any]], pictures: dict[str, bytes]
) -> list[dict[str, Any]]:
    """The report is worth having without pictures too, so storage may be down."""
    if not pictures or not settings.SUPABASE_URL:
        return [{**page, "pictures": {}} for page in pages]
    if not TestRun.objects.filter(pk=test.pk).update(pictures=list(pictures)):
        raise GONE
    stored = set()
    for key, content in pictures.items():
        try:
            storage.upload(key, io.BytesIO(content), len(content), "image/jpeg", replace=True)
            stored.add(key)
        except storage.StorageError:
            logger.exception("The report goes without its pictures")
            break
    return [
        {**page, "pictures": {s: key for s, key in page["pictures"].items() if key in stored}}
        for page in pages
    ]


def _save(test: TestRun, report: dict[str, Any], tested: str) -> None:
    """Takes the place of the report before."""
    try:
        with transaction.atomic():
            files.lock(test.project)
            test.refresh_from_db()
            test.report, test.fingerprint = report, tested
            test.save(update_fields=["report", "fingerprint"])
            old = test.project.test_runs.filter(created_at__lt=test.created_at)
            files.delete_from_storage([key for one in old for key in one.pictures])
            old.delete()
    except (Http404, TestRun.DoesNotExist):
        # Deleted while we were testing. Its pictures may have come after the clean-up.
        keys = [page_key for page in report["pages"] for page_key in page["pictures"].values()]
        files.delete_from_storage(keys)
        raise GONE from None
