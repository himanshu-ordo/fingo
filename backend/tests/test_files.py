import io
import uuid

import httpx
import pytest
from django.core.files.uploadedfile import SimpleUploadedFile
from django.db import IntegrityError, transaction
from rest_framework.test import APIClient

from apps.accounts.models import User
from apps.core import storage
from apps.jobs import service as jobs
from apps.projects import paths
from apps.projects.models import Project, ProjectFile

pytestmark = pytest.mark.django_db

PNG = b"\x89PNG\r\n\x1a\n" + b"\0" * 40


class FakeStorage:
    def __init__(self) -> None:
        self.objects: dict[str, bytes] = {}
        self.down = False

    def _check(self) -> None:
        if self.down:
            raise storage.StorageError("down")

    def upload(self, key, content, size, content_type) -> None:
        self._check()
        content.seek(0)
        self.objects[key] = content.read()
        assert len(self.objects[key]) == size

    def delete(self, keys) -> None:
        self._check()
        for key in keys:
            self.objects.pop(key, None)

    def link(self, key) -> str:
        self._check()
        return f"https://storage.test/{key}?token=x"


@pytest.fixture
def bucket(monkeypatch) -> FakeStorage:
    fake = FakeStorage()
    for name in ("upload", "delete", "link"):
        monkeypatch.setattr(storage, name, getattr(fake, name))
    # Background work happens at once here. test_jobs.py covers how it is sent and retried.
    monkeypatch.setattr(jobs, "send", jobs.run)
    return fake


@pytest.fixture
def owner() -> User:
    return User.objects.create_user("ada@example.com")


@pytest.fixture
def api(owner) -> APIClient:
    client = APIClient()
    client.force_login(owner)
    return client


@pytest.fixture
def project(owner) -> Project:
    return Project.objects.create(owner=owner, name="Bakery", goal="A site")


@pytest.fixture
def url(project) -> str:
    return f"/api/v1/projects/{project.pk}/files"


def create(api, url, path="index.html", content="<h1>Hi</h1>"):
    return api.post(url, {"path": path, "content": content}, format="json")


def upload(api, url, path="img/logo.png", content=PNG):
    file = SimpleUploadedFile(path.rpartition("/")[2], content)
    return api.post(f"{url}/upload", {"path": path, "file": file}, format="multipart")


def error(response, field) -> str:
    assert response.status_code == 400, response.content
    return response.json()["error"]["details"][field][0]


# Phase 3 integration test: a user can create a project and persist multiple files.
def test_create_list_read_change_and_delete(api) -> None:
    made = api.post("/api/v1/projects", {"name": "B", "goal": "G"}, format="json").json()["data"]
    url = f"/api/v1/projects/{made['id']}/files"
    created = create(api, url)
    assert created.status_code == 201
    file = created.json()["data"]
    assert (file["kind"], file["content_type"], file["size"]) == ("text", "text/html", 11)
    create(api, url, "css/site.css", " body { color: teal }\n")
    create(api, url, "js/app.js", "")

    listing = api.get(url).json()["data"]
    assert [f["path"] for f in listing] == ["css/site.css", "index.html", "js/app.js"]
    assert "content" not in listing[0]
    css = api.get(f"{url}/{listing[0]['id']}").json()["data"]
    assert css["content"] == " body { color: teal }\n"  # Kept exactly, spaces included.

    change = {"version": 1, "content": "<h1>Héllo</h1>", "path": "home.html"}
    changed = api.patch(f"{url}/{file['id']}", change, format="json").json()["data"]
    assert (changed["version"], changed["path"], changed["size"]) == (2, "home.html", 15)
    assert api.get(f"{url}/{file['id']}").json()["data"]["content"] == "<h1>Héllo</h1>"

    assert api.delete(f"{url}/{file['id']}").status_code == 204
    assert api.get(f"{url}/{file['id']}").status_code == 404


def test_an_old_version_cannot_overwrite_a_newer_one(api, url) -> None:
    file = create(api, url).json()["data"]
    address = f"{url}/{file['id']}"
    assert api.patch(address, {"version": 1, "content": "a"}, format="json").status_code == 200
    late = api.patch(address, {"version": 1, "content": "b"}, format="json")
    assert late.status_code == 409
    assert late.json()["error"]["code"] == "version_conflict"
    assert ProjectFile.objects.get().content == "a"
    assert "required" in error(api.patch(address, {"content": "c"}, format="json"), "version")


def test_files_of_other_people_do_not_exist(api, url, project, bucket) -> None:
    file = create(api, url).json()["data"]
    grace = APIClient()
    grace.force_login(User.objects.create_user("grace@example.com"))
    own = Project.objects.create(
        owner=User.objects.get(email="grace@example.com"), name="G", goal="G"
    )
    assert grace.get(url).status_code == 404
    assert create(grace, url, "x.html").status_code == 404
    assert upload(grace, url).status_code == 404
    # Nor can a file be reached through one's own project.
    for base in (url, f"/api/v1/projects/{own.pk}/files"):
        address = f"{base}/{file['id']}"
        assert grace.get(address).status_code == 404
        assert grace.patch(address, {"version": 1, "content": ""}, format="json").status_code == 404
        assert grace.delete(address).status_code == 404
    assert not bucket.objects
    assert APIClient().get(url).status_code == 401
    assert ProjectFile.objects.get().version == 1


def test_paths_are_checked_and_unique(api, url) -> None:
    create(api, url, "index.html")
    assert "letters" in error(create(api, url, "../x.html"), "path")
    assert "already exists" in error(create(api, url, "INDEX.html"), "path")
    assert "fit" in error(create(api, url, "index.html/a.css"), "path")
    assert "Upload" in error(create(api, url, "photo.png"), "path")
    other = create(api, url, "b.css").json()["data"]
    renamed = {"version": 1, "path": "index.html"}
    assert "already" in error(api.patch(f"{url}/{other['id']}", renamed, format="json"), "path")
    case_only = {"version": 1, "path": "B.css"}
    assert api.patch(f"{url}/{other['id']}", case_only, format="json").status_code == 200


def test_the_database_itself_refuses_two_files_with_one_path(project) -> None:
    make = {"project": project, "content_type": "text/css", "size": 0}
    ProjectFile.objects.create(path="a.css", **make)
    with pytest.raises(IntegrityError), transaction.atomic():
        ProjectFile.objects.create(path="A.css", **make)


def test_limits(api, url, monkeypatch) -> None:
    big = "é" * (paths.MAX_TEXT_BYTES // 2 + 1)
    assert "too large" in error(create(api, url, content=big), "content")
    assert create(api, url, content=big[:-1]).status_code == 201
    monkeypatch.setattr(paths, "MAX_FILES", 1)
    assert "at most" in error(create(api, url, "b.html"), "path")


@pytest.mark.parametrize("content", ["a\0b", "\ud800"])
def test_text_that_postgres_cannot_store_is_refused(api, url, content) -> None:
    body = '{"path": "a.txt", "content": "%s"}' % content.encode("unicode_escape").decode().replace(  # noqa: UP031
        "\\x00", "\\u0000"
    )
    assert api.post(url, body, content_type="application/json").status_code == 400


def test_an_uploaded_image_goes_to_storage(
    api, url, bucket, django_capture_on_commit_callbacks
) -> None:
    response = upload(api, url)
    assert response.status_code == 201
    file = response.json()["data"]
    assert (file["kind"], file["content_type"], file["size"]) == ("asset", "image/png", len(PNG))
    assert list(bucket.objects.values()) == [PNG]
    saved = ProjectFile.objects.get()
    assert saved.content == ""
    detail = api.get(f"{url}/{file['id']}").json()["data"]
    assert detail["content"] is None
    assert saved.storage_key in detail["url"]

    address = f"{url}/{file['id']}"
    moved = api.patch(address, {"version": 1, "path": "a/b.png"}, format="json")
    assert moved.status_code == 200
    assert "become" in error(
        api.patch(address, {"version": 2, "path": "a.jpg"}, format="json"), "path"
    )
    assert "no text" in error(
        api.patch(address, {"version": 2, "content": "x"}, format="json"), "content"
    )

    with django_capture_on_commit_callbacks(execute=True):
        api.delete(address)
    assert not bucket.objects


def test_deleting_a_project_empties_storage(
    api, url, project, bucket, django_capture_on_commit_callbacks
) -> None:
    upload(api, url)
    create(api, url)
    with django_capture_on_commit_callbacks(execute=True):
        assert api.delete(f"/api/v1/projects/{project.pk}").status_code == 204
    assert not bucket.objects
    assert not ProjectFile.objects.exists()


@pytest.mark.parametrize(
    ("path", "content", "message"),
    [
        ("a.png", b"<script>alert(1)</script>", "not a real"),
        ("a.jpg", PNG, "not a real"),
        ("a.png", b"", "empty"),
        ("a.html", b"\xff\xfe\x00", "UTF-8"),
        ("a.txt", b"a\0b", "not a text"),
    ],
)
def test_uploads_must_be_what_they_claim(api, url, bucket, path, content, message) -> None:
    assert message in error(upload(api, url, path, content), "file")
    assert not bucket.objects


def test_an_uploaded_text_file_is_editable_text(api, url, bucket) -> None:
    file = upload(api, url, "index.html", b"\xef\xbb\xbf<p>Hi</p>").json()["data"]
    assert file["kind"] == "text"
    assert ProjectFile.objects.get().content == "<p>Hi</p>"
    assert not bucket.objects


def test_upload_limits(api, url, bucket, monkeypatch) -> None:
    monkeypatch.setattr(paths, "MAX_ASSET_BYTES", 1000)
    assert "too large" in error(upload(api, url, content=PNG + b"\0" * 1000), "file")
    assert "too large" in error(upload(api, url, content=PNG + b"\0" * 70_000), "file")
    monkeypatch.setattr(paths, "MAX_OWNER_ASSET_BYTES", len(PNG))
    assert upload(api, url).status_code == 201
    assert "in total" in error(upload(api, url, "b.png"), "file")
    assert len(bucket.objects) == 1


def test_storage_trouble_is_a_503_and_saves_nothing(api, url, bucket) -> None:
    bucket.down = True
    assert upload(api, url).status_code == 503
    assert not ProjectFile.objects.exists()
    bucket.down = False
    file = upload(api, url).json()["data"]
    bucket.down = True
    assert api.get(f"{url}/{file['id']}").status_code == 503


def test_a_file_that_loses_the_race_for_a_path_leaves_nothing_in_storage(
    api, url, project, bucket, monkeypatch, django_capture_on_commit_callbacks
) -> None:
    real = bucket.upload

    def slow_upload(*args) -> None:
        real(*args)
        ProjectFile.objects.create(
            project=project, path="IMG/logo.png", content_type="image/png", size=1
        )

    monkeypatch.setattr(storage, "upload", slow_upload)
    with django_capture_on_commit_callbacks(execute=True):
        assert "already exists" in error(upload(api, url), "path")
    assert not bucket.objects


def test_the_storage_client(monkeypatch, settings) -> None:
    settings.SUPABASE_URL = "https://x.supabase.co"
    settings.SUPABASE_SECRET_KEY = "sb_secret_x"
    settings.SUPABASE_STORAGE_BUCKET = "assets"
    sent = []

    def request(method, url, **options) -> httpx.Response:
        if "content" in options:
            options["content"] = b"".join(options["content"])
        sent.append((method, url, options))
        body = {"signedURL": "/object/sign/assets/a/b?token=t"}
        return httpx.Response(200, json=body, request=httpx.Request(method, url))

    monkeypatch.setattr(httpx, "request", request)
    storage.upload("a/b", io.BytesIO(PNG), len(PNG), "image/png")
    storage.delete(["a/b"])
    storage.delete([])
    link = storage.link("a/b")
    assert link == "https://x.supabase.co/storage/v1/object/sign/assets/a/b?token=t"
    assert [(m, u.partition("/v1")[2]) for m, u, _ in sent] == [
        ("POST", "/object/assets/a/b"),
        ("DELETE", "/object/assets"),
        ("POST", "/object/sign/assets/a/b"),
    ]
    assert sent[0][2]["content"] == PNG
    assert all(options["headers"]["apikey"] == "sb_secret_x" for _, _, options in sent)


def test_storage_errors_have_one_type(monkeypatch, settings) -> None:
    settings.SUPABASE_URL = ""
    with pytest.raises(storage.StorageError):
        storage.link("a")
    settings.SUPABASE_URL = "http://127.0.0.1:1"
    settings.SUPABASE_SECRET_KEY = "x"
    with pytest.raises(storage.StorageError):
        storage.link("a")


def test_unknown_file(api, url) -> None:
    assert api.get(f"{url}/{uuid.uuid4()}").status_code == 404
