"""Runs a separate Celery worker process against real Redis and Postgres."""

import os
import subprocess
import sys
import uuid
from collections.abc import Iterator

import pytest
from django.conf import settings
from django.db import connection

from apps.core.tasks import heartbeat

pytestmark = pytest.mark.integration


@pytest.fixture
def queue() -> Iterator[str]:
    # A private queue, so a worker from `make dev` cannot take the job instead.
    name = f"test-{uuid.uuid4()}"
    worker = subprocess.Popen(  # noqa: S603
        [sys.executable, "-m", "celery", "-A", "config", "worker"]
        + ["--concurrency", "1", "--queues", name, "--hostname", f"{name}@test"],
        cwd=settings.BASE_DIR,
        # Names the worker's database connections, so a test can find them.
        env={**os.environ, "PGAPPNAME": name},
    )
    yield name
    worker.terminate()
    worker.wait(timeout=15)


def test_worker_receives_and_completes_a_heartbeat(queue: str) -> None:
    result = heartbeat.apply_async(queue=queue)
    assert result.get(timeout=30)["worker"] == f"{queue}@test"


@pytest.mark.django_db
def test_worker_survives_losing_its_database_connection(queue: str) -> None:
    heartbeat.apply_async(queue=queue).get(timeout=30)
    with connection.cursor() as cursor:
        # What a database restart or a pooler timeout does to an idle worker.
        cursor.execute(
            "SELECT pg_terminate_backend(pid) FROM pg_stat_activity WHERE application_name = %s",
            [queue],
        )
    assert heartbeat.apply_async(queue=queue).get(timeout=30)["worker"] == f"{queue}@test"
