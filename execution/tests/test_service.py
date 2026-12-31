import pytest
from fastapi.testclient import TestClient
from pydantic import ValidationError

from app.config import Settings
from tests.conftest import TOKEN


def test_liveness_is_public(client: TestClient) -> None:
    response = client.get("/health/live")
    assert response.status_code == 200
    assert response.json() == {"status": "ok"}


def test_ping_accepts_the_internal_token(client: TestClient) -> None:
    response = client.get("/internal/v1/ping", headers={"X-Internal-Token": TOKEN})
    assert response.status_code == 200


@pytest.mark.parametrize("headers", [{}, {"X-Internal-Token": "wrong"}, {"X-Internal-Token": ""}])
def test_ping_rejects_missing_or_wrong_tokens(client: TestClient, headers: dict[str, str]) -> None:
    assert client.get("/internal/v1/ping", headers=headers).status_code == 401


def test_api_schema_is_hidden_by_default(client: TestClient) -> None:
    assert client.get("/openapi.json").status_code == 404


@pytest.mark.parametrize("token", [None, "", "too-short"])
def test_refuses_to_start_without_a_strong_token(
    monkeypatch: pytest.MonkeyPatch, token: str | None
) -> None:
    monkeypatch.delenv("INTERNAL_TOKEN", raising=False)
    if token is not None:
        monkeypatch.setenv("INTERNAL_TOKEN", token)
    with pytest.raises(ValidationError):
        Settings(_env_file=None)
