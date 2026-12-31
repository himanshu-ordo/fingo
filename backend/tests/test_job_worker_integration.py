"""Jobs with a separate worker process, real Redis and real Postgres."""

import os
import signal
import subprocess
import sys
import time
import uuid
from collections.abc import Callable, Iterator
from functools import partial

import pytest
from celery import current_app
from django.conf import settings
from django.db import connection
from django.utils import timezone
from rest_framework.test import APIClient

from apps.accounts.models import User
from apps.jobs import registry, service
from apps.jobs.models import Job
from apps.projects.models import Project

pytestmark = [pytest.mark.integration, pytest.mark.django_db(transaction=True)]


def wait_for(done: Callable[[], bool], seconds: float) -> None:
    deadline = time.monotonic() + seconds
    while not done():
        assert time.monotonic() < deadline, "Timed out"
        time.sleep(0.2)


@pytest.fixture
def start_worker(monkeypatch, tmp_path) -> Iterator[Callable[[], subprocess.Popen]]:
    # A private queue, so a worker from `make dev` cannot take the jobs instead.
    queue = f"test-{uuid.uuid4()}"
    monkeypatch.setattr(current_app, "send_task", partial(current_app.send_task, queue=queue))
    db = connection.settings_dict
    url = f"postgresql://{db['USER']}:{db['PASSWORD']}@{db['HOST']}:{db['PORT']}/{db['NAME']}"
    workers = []

    def start() -> subprocess.Popen:
        worker = subprocess.Popen(  # noqa: S603
            [sys.executable, "-m", "celery", "-A", "tests.worker_app", "worker", "--beat"]
            + ["--concurrency", "1", "--hostname", f"{queue}@test"],
            cwd=settings.BASE_DIR,
            env={
                **os.environ,
                "DATABASE_URL": url,
                "CELERY_QUEUE": queue,
                "TMPDIR": str(tmp_path),  # Its own beat schedule.
            },
            start_new_session=True,  # So that killing it takes its children along.
        )
        workers.append(worker)
        return worker

    yield start
    for worker in workers:
        if worker.poll() is None:
            worker.terminate()
            worker.wait(timeout=20)


# Phase 4 integration test: Django submits a background job and retrieves its final status.
def test_a_check_goes_through_a_real_worker(start_worker) -> None:
    start_worker()
    user = User.objects.create_user("ada@example.com")
    project = Project.objects.create(owner=user, name="B", goal="G")
    api = APIClient()
    api.force_login(user)
    job = api.post(f"/api/v1/projects/{project.pk}/checks").json()["data"]

    def finished() -> bool:
        job.update(api.get(f"/api/v1/jobs/{job['id']}").json()["data"])
        return job["status"] in ("succeeded", "failed")

    wait_for(finished, 30)
    assert job["status"] == "succeeded"
    assert "no index.html" in job["result"]["problems"][0]["message"]


def test_a_job_outlives_the_worker_that_is_killed_while_doing_it(start_worker, monkeypatch) -> None:
    monkeypatch.setitem(registry._kinds, "test.slow_once", registry.Kind(lambda job: None, (), 5))
    worker = start_worker()
    job = service.enqueue("test.slow_once", {})
    wait_for(lambda: Job.objects.get().status == "running", 30)
    os.killpg(worker.pid, signal.SIGKILL)
    worker.wait(timeout=10)

    start_worker()
    # Skip the eleven minutes after which a silent worker counts as dead, and the pause.
    Job.objects.update(due_at=timezone.now())
    wait_for(lambda: Job.objects.get().status == "queued", 40)
    Job.objects.update(due_at=timezone.now())
    wait_for(lambda: Job.objects.get().status == "succeeded", 40)
    job.refresh_from_db()
    assert job.result == {"attempt": 2}
