import os
import subprocess
import sys
import uuid

import pytest
from rest_framework.test import APIClient

from apps.core import views


@pytest.fixture
def api(settings) -> APIClient:
    settings.ENABLE_DIAGNOSTICS = True
    return APIClient()


@pytest.mark.parametrize(
    ("method", "path"),
    [
        ("get", "/api/v1/system/status"),
        ("post", "/api/v1/system/heartbeats"),
        ("get", f"/api/v1/system/heartbeats/{uuid.uuid4()}"),
    ],
)
def test_diagnostics_do_not_exist_when_disabled(settings, method, path) -> None:
    settings.ENABLE_DIAGNOSTICS = False
    response = getattr(APIClient(), method)(path)
    assert response.status_code == 404
    assert response.json()["error"]["code"] == "not_found"


REQUEST_WITHOUT_REDIS = """
import django
django.setup()
from django.test import Client
response = Client(headers={"host": "localhost"}).post("/api/v1/system/heartbeats")
print(response.status_code, response.json()["error"]["code"])
"""


def test_heartbeat_returns_503_when_redis_is_really_unreachable(settings) -> None:
    # A separate process, because Celery keeps its connections once they are made.
    # Mocking the error hid that Celery raises a different one than expected.
    result = subprocess.run(  # noqa: S603
        [sys.executable, "-c", REQUEST_WITHOUT_REDIS],
        cwd=settings.BASE_DIR,
        env={
            **os.environ,
            "DJANGO_SETTINGS_MODULE": "config.settings",
            "REDIS_URL": "redis://127.0.0.1:1/0",
            "DEBUG": "true",
        },
        capture_output=True,
        text=True,
        timeout=30,
    )
    assert result.stdout.strip() == "503 service_unavailable", result.stderr


class FailedResult:
    state = "FAILURE"
    result = RuntimeError("internal detail")

    def __init__(self, task_id: str) -> None: ...


def test_failed_heartbeat_hides_the_exception(api, monkeypatch) -> None:
    monkeypatch.setattr(views, "AsyncResult", FailedResult)
    response = api.get(f"/api/v1/system/heartbeats/{uuid.uuid4()}")
    assert response.json()["data"]["status"] == "failed"
    assert response.json()["data"]["result"] is None


def test_unknown_url_uses_the_api_error_shape(api, settings) -> None:
    settings.DEBUG = False
    response = api.get("/api/v1/nope")
    assert response.status_code == 404
    assert response.json()["error"] == {
        "code": "not_found",
        "message": "Not found.",
        "details": None,
    }


def test_wrong_method_uses_the_api_error_shape(api) -> None:
    response = api.delete("/api/v1/health/live")
    assert response.status_code == 405
    assert response.json()["error"]["code"] == "method_not_allowed"
