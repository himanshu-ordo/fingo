import io
import zipfile
from typing import Any

import httpx
import pytest
from rest_framework.test import APIClient

from apps.accounts.models import User
from apps.core import storage
from apps.exports import export
from apps.exports.models import Export
from apps.jobs import service as jobs
from apps.jobs.models import Job
from apps.projects import files
from apps.projects.models import Project, ProjectFile

pytestmark = pytest.mark.django_db

PAGE = "<!doctype html>\n<h1>Pão fresco 🥖</h1>\r\n<img src='img/a.png'>"
PNG = b"\x89PNG\r\n\x1a\n" + bytes(range(256)) * 700


@pytest.fixture(autouse=True)
def bucket(settings, monkeypatch) -> dict[str, bytes]:
    settings.SUPABASE_URL = "https://storage.test"
    settings.EXECUTION_SERVICE_URL = ""
    stored = {"assets/a": PNG}

    def upload(key, content, size, content_type, *, replace=False) -> None:
        assert replace, "A job that runs twice would fail."
        content.seek(0)  # As the real one does.
        stored[key] = content.read()
        assert (len(stored[key]), content_type) == (size, "application/zip")

    def download(key, target) -> None:
        if key not in stored:
            raise storage.StorageError(f"{key}: 404")
        target.write(stored[key])

    monkeypatch.setattr(storage, "upload", upload)
    monkeypatch.setattr(storage, "download", download)
    monkeypatch.setattr(storage, "delete", lambda keys: [stored.pop(key, None) for key in keys])
    monkeypatch.setattr(
        storage, "link", lambda key, seconds, download: f"https://s.test/{key}?{seconds}&{download}"
    )
    return stored


@pytest.fixture
def project() -> Project:
    owner = User.objects.create_user("ada@example.com")
    project = Project.objects.create(owner=owner, name="Ada's Bakery!", goal="A site")
    files.create_text(project, "index.html", PAGE)
    files.create_text(project, "css/style.css", "h1 { color: teal }" * 100)
    image = {"content_type": "image/png", "size": len(PNG), "storage_key": "assets/a"}
    ProjectFile.objects.create(project=project, path="img/a.png", **image)
    return project


@pytest.fixture
def api(project) -> APIClient:
    client = APIClient()
    client.force_login(project.owner)
    return client


@pytest.fixture
def url(project) -> str:
    return f"/api/v1/projects/{project.pk}/exports"


def run_all() -> None:
    while job := Job.objects.filter(status=Job.Status.QUEUED).first():
        jobs.run(job.pk)


def exported(api, url) -> dict[str, Any]:
    response = api.post(url)
    assert response.status_code == 202, response.json()
    run_all()
    job = api.get(f"/api/v1/jobs/{response.json()['data']['id']}").json()["data"]
    assert job["status"] == "succeeded", job
    return job["result"]


def test_the_archive_has_every_file_as_it_is(api, url, project, bucket) -> None:
    result = exported(api, url)
    found = Export.objects.get()
    archive = bucket[found.storage_key]
    assert result == {
        "export_id": str(found.pk),
        "name": "adas-bakery.zip",
        "files": 3,
        "size": len(archive),
        "needs_server": False,
    }
    with zipfile.ZipFile(io.BytesIO(archive)) as source:
        assert source.namelist() == ["css/style.css", "img/a.png", "index.html"]
        assert source.read("index.html") == PAGE.encode()
        assert source.read("img/a.png") == PNG
        assert source.getinfo("css/style.css").compress_size < 200
        assert source.getinfo("index.html").date_time[0] >= 2026
    link = api.get(f"{url}/{found.pk}/link").json()["data"]["url"]
    assert link == f"https://s.test/{found.storage_key}?60&adas-bakery.zip"


def test_the_same_files_are_packed_once(api, url, project, bucket) -> None:
    first = api.post(url).json()["data"]
    assert api.post(url).json()["data"]["id"] == first["id"]  # Still on its way.
    run_all()
    again = api.post(url).json()["data"]
    assert (again["id"], again["status"]) == (first["id"], "succeeded")

    old = Export.objects.get()
    files.create_text(project, "about.html", "<h1>About</h1>")
    assert exported(api, url)["files"] == 4
    new = Export.objects.get()
    assert new.pk != old.pk
    assert set(bucket) == {"assets/a", new.storage_key}
    assert api.get(f"{url}/{old.pk}/link").status_code == 404


def test_an_archive_that_is_wrong_is_never_offered(api, url, project, bucket) -> None:
    bucket["assets/a"] = PNG[:-1]
    api.post(url)
    run_all()
    assert Job.objects.get().status == Job.Status.FAILED
    assert list(bucket) == ["assets/a"]
    assert api.get(f"{url}/{Export.objects.get().pk}/link").status_code == 404
    # Trying again starts a new one.
    bucket["assets/a"] = PNG
    exported(api, url)


@pytest.mark.parametrize("damage", ["cut", "flip", "extra"])
def test_the_check_finds_damage(project, damage) -> None:
    rows = list(project.files.order_by("path"))
    archive = io.BytesIO()
    export.pack(rows, archive)
    export.check(rows, archive)
    data = bytearray(archive.getvalue())
    if damage == "cut":
        data = data[:-30]
    elif damage == "flip":
        data[data.index(PNG[:8]) + 5000] ^= 1
    else:
        rows = rows[:-1]
    with pytest.raises(export.BrokenArchive):
        export.check(rows, io.BytesIO(data))


def test_storage_that_is_down_is_tried_again(api, url, bucket) -> None:
    image = bucket.pop("assets/a")
    job_id = api.post(url).json()["data"]["id"]
    jobs.run(job_id)
    assert Job.objects.get(pk=job_id).status == Job.Status.QUEUED
    bucket["assets/a"] = image
    jobs.run(job_id)
    assert Job.objects.get(pk=job_id).status == Job.Status.SUCCEEDED


def test_deleting_a_project_deletes_its_archive(api, url, project, bucket) -> None:
    exported(api, url)
    files.delete_project(project)
    run_all()
    assert bucket == {}


def test_a_project_that_is_deleted_while_it_is_packed(
    api, url, project, bucket, monkeypatch
) -> None:
    def upload(key, content, size, content_type, *, replace=False) -> None:
        Project.objects.filter(pk=project.pk).delete()
        bucket[key] = content.read()

    monkeypatch.setattr(storage, "upload", upload)
    job_id = api.post(url).json()["data"]["id"]
    jobs.run(job_id)
    assert Job.objects.get(pk=job_id).error_code == "project_deleted"
    run_all()
    assert list(bucket) == ["assets/a"]


def test_who_may_download_what(api, url, project, settings, monkeypatch) -> None:
    link = f"{url}/{exported(api, url)['export_id']}/link"
    stranger = APIClient()
    assert stranger.post(url).status_code == stranger.get(link).status_code == 401
    stranger.force_login(User.objects.create_user("eve@example.com"))
    assert stranger.post(url).status_code == stranger.get(link).status_code == 404
    # Not through a project of their own either.
    own = Project.objects.create(owner=User.objects.get(email="eve@example.com"), name="x")
    assert stranger.get(link.replace(str(project.pk), str(own.pk))).status_code == 404

    monkeypatch.setattr(export, "MAX_ZIP_BYTES", 1000)
    assert api.post(url).json()["error"]["code"] == "too_large"
    project.files.all().delete()
    assert api.post(url).json()["error"]["code"] == "no_files"
    settings.SUPABASE_URL = ""
    assert api.post(url).status_code == 503


@pytest.mark.parametrize(
    ("path", "content", "needs"),
    [
        ("a.html", "<link href='css/a.css'><a href='//x.test/'>x</a><script src=a.js></script>", 0),
        ("a.html", "<link href='/css/a.css'>", 1),
        ("a.html", "<img alt=x src=/a.png>", 1),
        ("a.html", '<script type="module" src="a.js"></script>', 1),
        ("a.css", "a { background: url(/a.png) }", 1),
        ("a.css", "a { background: url(a.png) }", 0),
        ("a.js", "const a = ' href=/x'", 0),
    ],
)
def test_what_does_not_work_from_a_folder(project, path, content, needs) -> None:
    assert export.needs_server(files.create_text(project, path, content)) is bool(needs)


@pytest.mark.parametrize(
    ("name", "expected"), [("面包店", "website.zip"), ("../..", "website.zip")]
)
def test_names_that_make_no_file_name(api, url, project, name, expected) -> None:
    Project.objects.filter(pk=project.pk).update(name=name)
    assert exported(api, url)["name"] == expected


def test_a_download_comes_in_parts(settings, monkeypatch) -> None:
    monkeypatch.undo()
    settings.SUPABASE_URL = "https://storage.test"
    settings.SUPABASE_SECRET_KEY = "sb_secret_x"
    settings.SUPABASE_STORAGE_BUCKET = "assets"
    answers = {"/storage/v1/object/authenticated/assets/a/b": httpx.Response(200, content=PNG)}
    transport = httpx.MockTransport(
        lambda request: answers.get(request.url.path, httpx.Response(404))
    )
    client = httpx.Client(transport=transport)
    monkeypatch.setattr(httpx, "stream", client.stream)
    target = io.BytesIO()
    storage.download("a/b", target)
    assert target.getvalue() == PNG
    with pytest.raises(storage.StorageError):
        storage.download("a/lost", target)
