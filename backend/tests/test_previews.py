import httpx
import pytest
from rest_framework.test import APIClient

from apps.accounts.models import User
from apps.core import execution_client, storage
from apps.jobs import service as jobs
from apps.jobs.models import Job
from apps.projects import files, previews
from apps.projects.models import Project, ProjectFile

pytestmark = pytest.mark.django_db


@pytest.fixture(autouse=True)
def service(settings, monkeypatch) -> dict[str, list]:
    """Stands in for the execution service, and remembers what it was given."""
    settings.EXECUTION_SERVICE_URL = "http://execution"
    settings.EXECUTION_SERVICE_TOKEN = "token"
    settings.PREVIEW_URL = "https://preview.test/"
    shown: dict[str, list] = {}

    def save(project_id, sent) -> dict:
        shown[str(project_id)] = sent
        return {"path": "/p/secret/", "revision": 3}

    monkeypatch.setattr(execution_client, "save_preview", save)
    monkeypatch.setattr(execution_client, "close_preview", shown.pop)
    return shown


@pytest.fixture
def project() -> Project:
    owner = User.objects.create_user("ada@example.com")
    return Project.objects.create(owner=owner, name="Bakery", goal="A site")


@pytest.fixture
def api(project) -> APIClient:
    client = APIClient()
    client.force_login(project.owner)
    return client


@pytest.fixture
def url(project) -> str:
    return f"/api/v1/projects/{project.pk}/preview"


def asset(project, path) -> None:
    kind = {"content_type": "image/png", "size": 1, "storage_key": f"key/{path}"}
    ProjectFile.objects.create(project=project, path=path, **kind)


def test_the_saved_files_are_shown(api, url, project, service, monkeypatch) -> None:
    files.create_text(project, "index.html", "<h1>Hi</h1>")
    asset(project, "a.png")
    asset(project, "lost.png")
    monkeypatch.setattr(storage, "links", lambda keys, seconds: {"key/a.png": "https://s.test/a"})
    response = api.post(url)
    assert response.status_code == 200
    assert response.json()["data"] == {"url": "https://preview.test/p/secret/", "revision": 3}
    assert service[str(project.pk)] == [
        {"path": "index.html", "content_type": "text/html", "content": "<h1>Hi</h1>"},
        {"path": "a.png", "content_type": "image/png", "link": "https://s.test/a"},
    ]


def test_storage_trouble_only_costs_the_images(api, url, project, service, monkeypatch) -> None:
    def fail(keys, seconds) -> None:
        raise storage.StorageError

    files.create_text(project, "index.html", "x")
    asset(project, "a.png")
    monkeypatch.setattr(storage, "links", fail)
    assert api.post(url).status_code == 200
    assert [file["path"] for file in service[str(project.pk)]] == ["index.html"]


def test_previews_are_private(api, url, project, service) -> None:
    files.create_text(project, "index.html", "x")
    stranger = APIClient()
    assert stranger.post(url).status_code == 401
    stranger.force_login(User.objects.create_user("grace@example.com"))
    assert stranger.post(url).status_code == 404
    assert service == {}


def test_what_cannot_be_shown(api, url, project, settings, monkeypatch) -> None:
    def code() -> tuple[int, str]:
        response = api.post(url)
        return response.status_code, response.json()["error"]["code"]

    files.create_text(project, "about.html", "x")
    assert code() == (409, "no_start_page")
    files.create_text(project, "index.html", "x" * 50)
    monkeypatch.setattr(previews, "MAX_TEXT_BYTES", 50)
    assert code() == (409, "too_large")
    monkeypatch.setattr(previews, "MAX_TEXT_BYTES", 51)

    def fail(project_id, sent) -> None:
        raise execution_client.ExecutionServiceError

    monkeypatch.setattr(execution_client, "save_preview", fail)
    assert code() == (503, "service_unavailable")
    settings.PREVIEW_URL = ""
    assert code() == (503, "service_unavailable")


def test_deleting_a_project_closes_its_preview(api, url, project, service) -> None:
    files.create_text(project, "index.html", "x")
    api.post(url)
    assert service
    files.delete_project(project)
    jobs.run(Job.objects.get(kind="preview.close").pk)
    assert service == {}


def test_links_to_many_assets(monkeypatch, settings) -> None:
    settings.SUPABASE_URL = "https://x.supabase.co"
    settings.SUPABASE_SECRET_KEY = "sb_secret_x"
    settings.SUPABASE_STORAGE_BUCKET = "assets"

    def request(method, address, **options) -> httpx.Response:
        assert address == "https://x.supabase.co/storage/v1/object/sign/assets"
        assert options["json"] == {"expiresIn": 60, "paths": ["a", "b"]}
        reply = [
            {"path": "a", "signedURL": "/object/sign/assets/a?token=t", "error": None},
            {"path": "b", "signedURL": None, "error": "not found"},
        ]
        return httpx.Response(200, json=reply, request=httpx.Request(method, address))

    monkeypatch.setattr(httpx, "request", request)
    link = "https://x.supabase.co/storage/v1/object/sign/assets/a?token=t"
    assert storage.links(["a", "b"], 60) == {"a": link}
    assert storage.links([], 60) == {}
