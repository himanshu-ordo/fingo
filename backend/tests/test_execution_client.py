import httpx
import pytest

from apps.core import execution_client


def reply(monkeypatch, status: int, **kwargs) -> dict:
    sent: dict = {}

    def request(method, url, **options) -> httpx.Response:
        sent.update(options, url=url)
        return httpx.Response(status, request=httpx.Request(method, url), **kwargs)

    monkeypatch.setattr(httpx, "request", request)
    return sent


def test_sends_the_internal_token_and_a_timeout(monkeypatch, settings) -> None:
    settings.EXECUTION_SERVICE_URL = "http://execution/"
    settings.EXECUTION_SERVICE_TOKEN = "token"
    sent = reply(monkeypatch, 200, json={"status": "ok"})
    assert execution_client.ping() == {"status": "ok"}
    assert sent["url"] == "http://execution/internal/v1/ping"
    assert sent["headers"] == {"X-Internal-Token": "token"}
    assert sent["timeout"] == settings.EXECUTION_SERVICE_TIMEOUT


@pytest.mark.parametrize(("status", "kwargs"), [(401, {}), (500, {}), (200, {"text": "not json"})])
def test_bad_replies_become_one_error_type(monkeypatch, status, kwargs) -> None:
    reply(monkeypatch, status, **kwargs)
    with pytest.raises(execution_client.ExecutionServiceError):
        execution_client.ping()


@pytest.mark.parametrize("url", ["http://127.0.0.1:1", ""])
def test_unreachable_or_unconfigured_service_becomes_the_same_error(settings, url) -> None:
    settings.EXECUTION_SERVICE_URL = url
    with pytest.raises(execution_client.ExecutionServiceError):
        execution_client.ping()
