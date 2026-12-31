import importlib
from collections.abc import Iterator

import pytest
from django.test import Client
from django.urls import clear_url_caches

from config import urls


@pytest.fixture
def client(settings, tmp_path) -> Iterator[Client]:
    (tmp_path / "index.html").write_text("<title>FINGO</title>")
    settings.FRONTEND_DIST = str(tmp_path)
    settings.DEBUG = False
    importlib.reload(urls)
    clear_url_caches()
    yield Client(headers={"host": "localhost"})
    settings.FRONTEND_DIST = ""
    importlib.reload(urls)
    clear_url_caches()


@pytest.mark.parametrize("path", ["/", "/status", "/projects/1/edit"])
def test_page_addresses_serve_the_react_app(client, path) -> None:
    response = client.get(path)
    assert response.status_code == 200
    assert b"FINGO" in b"".join(response.streaming_content)


@pytest.mark.parametrize("path", ["/api/v1/nope", "/assets/gone.js"])
def test_unknown_api_and_asset_addresses_stay_404(client, path) -> None:
    assert client.get(path).status_code == 404
