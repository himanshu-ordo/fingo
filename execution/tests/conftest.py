from collections.abc import Iterator
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from app.config import get_settings
from app.main import create_app

TOKEN = "t" * 40


@pytest.fixture
def client(monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> Iterator[TestClient]:
    monkeypatch.chdir(tmp_path)  # Keeps the developer's own .env out of the tests.
    monkeypatch.delenv("ENABLE_DOCS", raising=False)
    monkeypatch.setenv("INTERNAL_TOKEN", TOKEN)
    get_settings.cache_clear()
    with TestClient(create_app()) as test_client:
        yield test_client
    get_settings.cache_clear()
