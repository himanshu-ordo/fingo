import logging
import uuid
from datetime import timedelta

import pytest
from celery import current_app
from django.db import IntegrityError, transaction
from django.utils import timezone
from kombu.exceptions import OperationalError
from rest_framework.test import APIClient

from apps.accounts.models import User
from apps.core import correlation, storage
from apps.jobs import registry, service
from apps.jobs.models import Job
from apps.projects.models import Project, ProjectFile

pytestmark = pytest.mark.django_db


class Broker:
    """Stands in for Redis: remembers what was sent, and can be down."""

    def __init__(self) -> None:
        self.sent: list[uuid.UUID] = []
        self.down = False

    def send_task(self, name, args, **options) -> None:
        assert name == "jobs.run"
        if self.down:
            raise OperationalError("down")
        self.sent.append(uuid.UUID(args[0]))

    def work(self) -> None:
        """Do everything that was sent, like a worker."""
        while self.sent:
            service.run(self.sent.pop(0))


@pytest.fixture
def broker(monkeypatch) -> Broker:
    broker = Broker()
    monkeypatch.setattr(current_app, "send_task", broker.send_task)
    return broker


class Temporary(Exception):
    pass


@pytest.fixture
def handler(monkeypatch) -> dict:
    """A kind of job called "test". What it does is up to the test."""
    does: dict = {"run": lambda job: {"ok": True}, "calls": []}

    def handle(job: Job):
        does["calls"].append((job.attempts, correlation.current()))
        return does["run"](job)

    monkeypatch.setitem(registry._kinds, "test", registry.Kind(handle, (Temporary,), 3))
    return does


def fail_with(error: Exception):
    def run(job: Job) -> None:
        raise error

    return run


def make_due(job: Job) -> None:
    Job.objects.filter(pk=job.pk).update(due_at=timezone.now() - timedelta(seconds=1))


def test_a_job_is_sent_after_the_commit_and_runs_once(
    broker, handler, django_capture_on_commit_callbacks
) -> None:
    with django_capture_on_commit_callbacks(execute=True):
        job = service.enqueue("test", {"n": 1})
        assert broker.sent == []  # The transaction could still be rolled back.
    assert broker.sent == [job.pk]
    broker.sent.append(job.pk)  # Redis may deliver a message twice.
    broker.work()
    job.refresh_from_db()
    assert (job.status, job.result, job.attempts, job.due_at) == (
        "succeeded",
        {"ok": True},
        1,
        None,
    )
    assert handler["calls"] == [(1, job.correlation_id)]


def test_a_rollback_takes_the_job_with_it(broker, handler) -> None:
    with pytest.raises(ZeroDivisionError), transaction.atomic():
        service.enqueue("test", {})
        raise ZeroDivisionError
    assert not Job.objects.exists()


def test_a_job_survives_redis_being_down(
    broker, handler, django_capture_on_commit_callbacks
) -> None:
    broker.down = True
    with django_capture_on_commit_callbacks(execute=True):
        job = service.enqueue("test", {})
    assert service.relay() == 0
    broker.down = False
    assert service.relay() == 1
    assert service.relay() == 0  # Sent once, not on every round.
    broker.work()
    job.refresh_from_db()
    assert job.status == "succeeded"


def test_a_message_that_redis_lost_is_sent_again(broker, handler) -> None:
    job = service.enqueue("test", {})
    service.send(job.pk)
    broker.sent.clear()
    make_due(job)  # Ten minutes later.
    assert service.relay() == 1
    assert broker.sent == [job.pk]


def test_temporary_problems_are_retried_with_growing_pauses(broker, handler) -> None:
    handler["run"] = fail_with(Temporary())
    job = service.enqueue("test", {})
    waits = []
    for _ in range(2):
        service.run(job.pk)
        job.refresh_from_db()
        assert job.status == "queued"
        waits.append((job.due_at - timezone.now()).total_seconds())
        assert service.relay() == 0  # Not before its time.
        make_due(job)
        assert service.relay() == 1
    assert 15 < waits[0] < 25
    assert 45 < waits[1] < 75
    service.run(job.pk)
    job.refresh_from_db()
    assert (job.status, job.attempts, job.error_code) == ("failed", 3, "temporarily_unavailable")


@pytest.mark.parametrize(
    ("error", "code", "message"),
    [
        (registry.JobFailed("too_big", "This is too big."), "too_big", "This is too big."),
        (KeyError("secret detail"), "internal_error", "Something went wrong on our side."),
    ],
)
def test_permanent_problems_are_not_retried(handler, error, code, message) -> None:
    handler["run"] = fail_with(error)
    job = service.enqueue("test", {})
    service.run(job.pk)
    job.refresh_from_db()
    assert (job.status, job.attempts) == ("failed", 1)
    assert (job.error_code, job.error_message) == (code, message)


def test_a_job_whose_worker_died_is_done_by_another(broker, handler) -> None:
    job = service.enqueue("test", {})
    dead = service._take(job.pk)
    assert service._take(job.pk) is None  # Nobody else can have it now.
    assert service.relay() == 0
    make_due(job)
    service.relay()
    make_due(job)
    service.relay()
    broker.work()
    job.refresh_from_db()
    assert (job.status, job.attempts) == ("succeeded", 2)
    # The first worker was only slow and reports now. Too late: its word no longer counts.
    service._finish(dead, Job.Status.FAILED, error=("x", "x"))
    job.refresh_from_db()
    assert job.status == "succeeded"


def test_a_job_that_always_kills_its_worker_stops(broker, handler) -> None:
    job = service.enqueue("test", {})
    for _ in range(3):
        assert service._take(job.pk)
        make_due(job)
        service.relay()
    job.refresh_from_db()
    assert (job.status, job.attempts) == ("failed", 3)


def test_the_same_key_gives_the_same_job(handler) -> None:
    ada, grace = (User.objects.create_user(f"{n}@example.com") for n in ("ada", "grace"))
    first = service.enqueue("test", {"n": 1}, owner=ada, idempotency_key="key-0001")
    assert service.enqueue("test", {"n": 1}, owner=ada, idempotency_key="key-0001") == first
    assert service.enqueue("test", {"n": 1}, owner=grace, idempotency_key="key-0001") != first
    with pytest.raises(service.Conflict):
        service.enqueue("test", {"n": 2}, owner=ada, idempotency_key="key-0001")
    system = service.enqueue("test", {}, idempotency_key="key-0001")
    assert service.enqueue("test", {}, idempotency_key="key-0001") == system
    assert service.enqueue("test", {}) != service.enqueue("test", {})


def test_the_database_refuses_unfinished_work_without_a_next_moment() -> None:
    with pytest.raises(IntegrityError), transaction.atomic():
        Job.objects.create(kind="test", due_at=None)


def test_unknown_kinds() -> None:
    with pytest.raises(ValueError):
        service.enqueue("nope", {})
    job = Job.objects.create(kind="removed", due_at=timezone.now())
    service.run(job.pk)
    job.refresh_from_db()
    assert job.status == "failed"


# --- The API and the real kinds of job ------------------------------------------------------


@pytest.fixture
def owner() -> User:
    return User.objects.create_user("owner@example.com")


@pytest.fixture
def api(owner) -> APIClient:
    client = APIClient()
    client.force_login(owner)
    return client


@pytest.fixture
def project(owner) -> Project:
    project = Project.objects.create(owner=owner, name="B", goal="G")
    ProjectFile.objects.create(
        project=project,
        path="index.html",
        content="<img src=a.png>",
        content_type="text/html",
        size=15,
    )
    return project


# Phase 4 integration test, without the worker process: test_worker_integration.py has that.
def test_checking_a_project(
    api, project, broker, django_capture_on_commit_callbacks, caplog
) -> None:
    with django_capture_on_commit_callbacks(execute=True):
        response = api.post(f"/api/v1/projects/{project.pk}/checks")
    assert response.status_code == 202
    job = response.json()["data"]
    assert job["status"] == "queued"
    # One ID ties the request, the job and its log lines together.
    assert response["X-Correlation-ID"] == job["correlation_id"]
    url = f"/api/v1/jobs/{job['id']}"
    assert api.get(url).json()["data"]["status"] == "queued"
    broker.work()
    done = api.get(url).json()["data"]
    assert done["status"] == "succeeded"
    assert done["result"] == {
        "files": 1,
        "problems": [{"path": "index.html", "line": 1, "message": "a.png does not exist."}],
    }

    stranger = APIClient()
    assert stranger.get(url).status_code == 401
    stranger.force_login(User.objects.create_user("x@example.com"))
    assert stranger.get(url).status_code == 404
    assert stranger.post(f"/api/v1/projects/{project.pk}/checks").status_code == 404


def test_asking_twice_with_one_key_checks_once(api, project, broker) -> None:
    url = f"/api/v1/projects/{project.pk}/checks"
    ids = {
        api.post(url, headers={"Idempotency-Key": "abc-12345"}).json()["data"]["id"] for _ in "12"
    }
    assert len(ids) == 1
    assert Job.objects.count() == 1
    assert api.post(url, headers={"Idempotency-Key": "no spaces!"}).status_code == 400


def test_checking_a_project_that_was_deleted_meanwhile(api, project, broker) -> None:
    job = api.post(f"/api/v1/projects/{project.pk}/checks").json()["data"]
    project.delete()
    service.run(uuid.UUID(job["id"]))
    done = api.get(f"/api/v1/jobs/{job['id']}").json()["data"]
    assert done["error"] == {"code": "project_deleted", "message": "This project was deleted."}


def test_files_are_removed_from_storage_even_if_it_is_down_at_first(
    api, project, broker, monkeypatch, django_capture_on_commit_callbacks
) -> None:
    ProjectFile.objects.create(
        project=project, path="a.png", storage_key="p/a", content_type="image/png", size=1
    )
    deleted: list = []

    def down(keys) -> None:
        raise storage.StorageError("down")

    monkeypatch.setattr(storage, "delete", down)
    with django_capture_on_commit_callbacks(execute=True):
        assert api.delete(f"/api/v1/projects/{project.pk}").status_code == 204
    broker.work()
    job = Job.objects.get(kind="storage.delete")
    assert (job.status, job.owner) == ("queued", None)
    monkeypatch.setattr(storage, "delete", deleted.extend)
    make_due(job)
    service.relay()
    broker.work()
    assert deleted == ["p/a"]


def test_log_lines_carry_the_correlation_id() -> None:
    record = logging.LogRecord("x", logging.INFO, "", 0, "hi", None, None)
    value = uuid.uuid4()
    with correlation.use(value):
        correlation.LogFilter().filter(record)
    assert record.correlation_id == value
