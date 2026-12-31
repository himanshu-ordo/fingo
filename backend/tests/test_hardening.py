"""Rules that hold for the whole API, including endpoints that somebody adds later."""

import logging
import os
import subprocess
import sys
import time
from collections.abc import Iterator
from concurrent.futures import ThreadPoolExecutor
from datetime import timedelta
from pathlib import Path
from uuid import uuid4

import pytest
import redis
from django.contrib.sessions.models import Session
from django.db import OperationalError, connection
from django.urls import URLPattern, URLResolver, get_resolver, reverse
from django.utils import timezone
from rest_framework.test import APIClient

from apps.accounts.models import User
from apps.ai.models import Generation
from apps.core import cache, security
from apps.core.throttling import ApiThrottle
from apps.exports.models import Export
from apps.jobs import housekeeping
from apps.jobs import service as jobs
from apps.jobs.models import Job
from apps.jobs.tasks import relay
from apps.projects import files, snapshots
from apps.projects.models import Project, Snapshot

BACKEND = Path(__file__).resolve().parent.parent
# Everything else needs a signed-in user. Think twice before adding something here.
PUBLIC = {
    "auth-session",
    "auth-register",
    "auth-login",
    "health-live",
    "health-ready",
    # These do not exist in production, see test_diagnostics.py.
    "system-status",
    "heartbeat-create",
    "heartbeat-detail",
}


def endpoints(patterns=None) -> Iterator[URLPattern]:
    for one in get_resolver().url_patterns if patterns is None else patterns:
        if isinstance(one, URLResolver):
            yield from endpoints(one.url_patterns)
        elif hasattr(one.callback, "view_class"):
            yield one


ENDPOINTS = [
    pytest.param(one, method, id=f"{method} {one.name}")
    for one in endpoints()
    if one.name not in PUBLIC
    for method in ("get", "post", "patch", "put", "delete")
    if hasattr(one.callback.view_class, method)
]


@pytest.fixture
def ids(db, settings) -> dict[str, object]:
    settings.EXECUTION_SERVICE_URL = "http://execution"
    settings.SUPABASE_URL = "https://storage.test"
    ada = User.objects.create_user("ada@example.com")
    project = Project.objects.create(owner=ada, name="Bakery", goal="A site")
    file = files.create_text(project, "index.html", "<h1>Hi</h1>")
    job = jobs.enqueue("project.check", {"project_id": str(project.pk)}, owner=ada)
    snapshot = snapshots.take(project, Snapshot.Kind.SAVED)
    export = Export.objects.create(project=project, job=job, fingerprint="x")
    return {
        "project_id": project.pk,
        "file_id": file.pk,
        "job_id": job.pk,
        "snapshot_id": snapshot.pk,
        "export_id": export.pk,
    }


@pytest.mark.parametrize(("endpoint", "method"), ENDPOINTS)
def test_nobody_reaches_what_belongs_to_someone_else(endpoint, method, ids) -> None:
    names = endpoint.pattern.converters
    assert set(names) <= set(ids), "Add the new kind of ID to the fixture."
    url = reverse(endpoint.name, kwargs={name: ids[name] for name in names})
    before = [Project.objects.count(), Job.objects.count(), Snapshot.objects.count()]

    client = APIClient()
    assert getattr(client, method)(url).status_code == 401
    client.force_login(User.objects.create_user("eve@example.com"))
    if names:
        assert getattr(client, method)(url).status_code == 404
    assert before == [Project.objects.count(), Job.objects.count(), Snapshot.objects.count()]


def test_there_are_endpoints_to_look_at() -> None:
    assert len(ENDPOINTS) > 20


def test_every_answer_has_the_security_headers(client, settings) -> None:
    for url in ("/api/v1/health/live", "/api/v1/nothing", "/nothing"):
        response = client.get(url)
        assert "script-src 'self';" in response["Content-Security-Policy"]
        assert "frame-ancestors 'none'" in response["Content-Security-Policy"]
        assert "camera=()" in response["Permissions-Policy"]
        assert response["X-Content-Type-Options"] == "nosniff"
        assert response["X-Frame-Options"] == "DENY"
        assert response["Referrer-Policy"] == "same-origin"
    assert client.get("/api/v1/health/live")["Cache-Control"] == "no-store"

    settings.PREVIEW_URL = "https://preview.test/"
    settings.SUPABASE_URL = "https://storage.test"
    policy = security.content_policy()
    assert "frame-src https://preview.test;" in policy
    assert "img-src 'self' data: blob: https://storage.test;" in policy


def test_the_production_settings_pass_djangos_own_check() -> None:
    settings = {
        "PATH": os.environ["PATH"],
        "DEBUG": "false",
        "SECRET_KEY": "0123456789abcdefghij" * 3,
        "DATABASE_URL": "postgresql://x@localhost/x",
        "REDIS_URL": "redis://localhost",
        "ALLOWED_HOSTS": "fingo.test",
        "EXECUTION_SERVICE_URL": "",
        "SUPABASE_URL": "",
    }
    command = [sys.executable, "manage.py", "check", "--deploy", "--fail-level", "WARNING"]
    result = subprocess.run(  # noqa: S603
        command, cwd=BACKEND, env=settings, capture_output=True, text=True
    )
    assert result.returncode == 0, result.stderr


def test_no_migration_is_missing(db) -> None:
    from django.core.management import call_command

    call_command("makemigrations", check=True, dry_run=True, verbosity=0)


def test_there_is_a_limit_for_everything_else(ids, monkeypatch) -> None:
    monkeypatch.setattr(ApiThrottle, "THROTTLE_RATES", {"api": "2/min"})
    client = APIClient()
    client.force_login(User.objects.get())
    url = f"/api/v1/projects/{ids['project_id']}/files"
    assert [client.get(url).status_code for _ in range(3)] == [200, 200, 429]
    # The limit is per person, and health checks have none.
    assert client.get("/api/v1/health/live").status_code == 200
    other = APIClient()
    other.force_login(User.objects.create_user("eve@example.com"))
    assert other.get("/api/v1/projects").status_code == 200


def test_a_database_that_is_down_is_a_503(ids, monkeypatch, caplog) -> None:
    client = APIClient()
    client.force_login(User.objects.get())

    def down(*args, **options):
        raise OperationalError("could not connect to db.internal as postgres")

    monkeypatch.setattr("apps.projects.views.projects_of", down)
    with caplog.at_level(logging.CRITICAL):
        response = client.get("/api/v1/projects")
    assert response.status_code == 503
    assert response.json()["error"]["code"] == "service_unavailable"
    assert "postgres" not in response.content.decode()


@pytest.mark.django_db(transaction=True)
def test_requests_that_arrive_together(settings) -> None:
    """Five times the same change at once: one wins, and nothing is done twice."""
    settings.SUPABASE_URL = "https://storage.test"
    ada = User.objects.create_user("ada@example.com")
    project = Project.objects.create(owner=ada, name="Bakery", goal="A site")
    file = files.create_text(project, "index.html", "<h1>Hi</h1>")
    url = f"/api/v1/projects/{project.pk}"

    def together(method: str, address: str, **data) -> list[int]:
        def one(number: int) -> int:
            try:
                client = APIClient()
                client.force_login(ada)
                body = {key: value.format(number) for key, value in data.items()}
                return getattr(client, method)(url + address, body, format="json").status_code
            finally:
                connection.close()

        with ThreadPoolExecutor(5) as pool:
            return sorted(pool.map(one, range(5)))

    change = {"version": "1", "content": "<h1>{}</h1>"}
    assert together("patch", f"/files/{file.pk}", **change) == [200, 409, 409, 409, 409]
    assert project.files.get().version == 2
    assert together("post", "/files", path="a.css", content="{}") == [201, 400, 400, 400, 400]
    assert together("post", "/exports") == [202] * 5
    assert Job.objects.filter(kind="project.export").count() == 1
    assert Export.objects.count() == 1


def test_housekeeping_keeps_what_is_needed(ids) -> None:
    ada, project = User.objects.get(), Project.objects.get()
    long_ago = timezone.now() - timedelta(days=31)
    Job.objects.all().delete()

    def job(finished_at, **changes) -> Job:
        values = {"status": Job.Status.SUCCEEDED, "finished_at": finished_at, **changes}
        return Job.objects.create(kind="project.check", owner=ada, **values)

    job(long_ago)
    kept = {
        job(timezone.now()).pk,
        Job.objects.create(kind="project.check", due_at=long_ago).pk,
        Generation.objects.create(project=project, job=job(long_ago)).job_id,
        Export.objects.create(project=project, job=job(long_ago)).job_id,
    }
    Session.objects.create(session_key="old", expire_date=long_ago)
    Session.objects.create(session_key="new", expire_date=timezone.now() + timedelta(days=1))
    assert housekeeping.clean() == {"jobs": 1, "sessions": 1}
    assert set(Job.objects.values_list("pk", flat=True)) == kept
    assert Session.objects.get().session_key == "new"


def test_the_worker_shows_that_it_is_alive(db, settings, tmp_path) -> None:
    settings.WORKER_ALIVE_FILE = str(tmp_path / "alive")
    relay()
    assert (tmp_path / "alive").exists()


def test_unknown_ids_are_not_errors(ids) -> None:
    client = APIClient()
    client.force_login(User.objects.get())
    for url in (f"projects/{uuid4()}", f"jobs/{uuid4()}", "projects/1", "projects/%00"):
        assert client.get(f"/api/v1/{url}").status_code == 404


def test_redis_connections_are_shared_and_end_when_it_is_quiet(db, settings, monkeypatch) -> None:
    server = redis.from_url(settings.REDIS_URL)

    def opened() -> int:
        return server.info("stats")["total_connections_received"]

    def still_open() -> int:
        return server.info("clients")["connected_clients"]

    def request() -> None:
        # Django makes one of these for each thread.
        one = cache.RedisCache(settings.REDIS_URL, {})
        one.get("fingo-test")
        assert jobs.send(uuid4())
        one.close()

    monkeypatch.setattr(cache, "QUIET_SECONDS", 0.5)
    # The setup of the tests may have used the cache, and be waiting for the normal time.
    monkeypatch.setattr(cache, "_waiting", False)
    start, before = still_open(), opened()
    for _ in range(5):
        request()
    assert still_open() > start
    assert opened() - before <= 3

    deadline = time.monotonic() + 5
    while still_open() > start and time.monotonic() < deadline:
        time.sleep(0.1)
    assert still_open() == start
    request()  # And they come back.
    assert still_open() > start
