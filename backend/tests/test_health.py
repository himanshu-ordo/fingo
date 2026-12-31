import pytest
from django.db import OperationalError
from rest_framework.test import APIClient

from apps.core import checks, execution_client


@pytest.fixture
def api() -> APIClient:
    return APIClient()


@pytest.fixture(autouse=True)
def healthy(monkeypatch: pytest.MonkeyPatch) -> None:
    for name in ("check_database", "check_redis", "check_execution"):
        monkeypatch.setattr(checks, name, lambda: None)


def fail(error: Exception):
    def check() -> None:
        raise error

    return check


def test_liveness_ignores_dependencies(api, monkeypatch) -> None:
    monkeypatch.setattr(checks, "check_database", fail(OperationalError()))
    response = api.get("/api/v1/health/live")
    assert response.status_code == 200
    assert response.json() == {"data": {"status": "ok"}}


def test_ready_when_dependencies_answer(api) -> None:
    response = api.get("/api/v1/health/ready")
    assert response.status_code == 200
    assert response.json()["data"]["components"] == {"database": "ok", "redis": "ok"}


@pytest.mark.parametrize("name", ["database", "redis"])
def test_not_ready_when_a_dependency_fails(api, monkeypatch, name) -> None:
    monkeypatch.setattr(checks, f"check_{name}", fail(OperationalError("host=secret-db")))
    response = api.get("/api/v1/health/ready")
    assert response.status_code == 503
    assert response.json()["data"]["components"][name] == "error"
    assert "secret-db" not in response.content.decode()


def test_execution_outage_degrades_status_but_not_readiness(api, monkeypatch, settings) -> None:
    settings.ENABLE_DIAGNOSTICS = True
    error = execution_client.ExecutionServiceError()
    monkeypatch.setattr(checks, "check_execution", fail(error))
    assert api.get("/api/v1/health/ready").status_code == 200
    body = api.get("/api/v1/system/status").json()["data"]
    assert body["status"] == "degraded"
    assert body["components"]["execution"] == "error"
