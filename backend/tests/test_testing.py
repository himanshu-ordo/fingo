import base64
from typing import Any

import pytest
from rest_framework.test import APIClient

from apps.accounts.models import User
from apps.core import execution_client, storage
from apps.jobs import service as jobs
from apps.jobs.models import Job
from apps.projects import files
from apps.projects.models import Project, ProjectFile
from apps.testing.models import TestRun

pytestmark = pytest.mark.django_db

JPEG = base64.b64encode(b"\xff\xd8\xff picture").decode()


def problem(check: str, message: str, **more: Any) -> dict[str, Any]:
    return {
        "check": check,
        "level": "problem",
        "page": "index.html",
        "message": message,
        "path": None,
        "line": None,
        **more,
    }


@pytest.fixture(autouse=True)
def browser(settings, monkeypatch) -> dict[str, Any]:
    """Stands in for the test browser. Tests change what it says."""
    settings.EXECUTION_SERVICE_URL = "http://execution"
    settings.EXECUTION_SERVICE_TOKEN = "token"
    settings.SUPABASE_URL = "https://storage.test"
    pictures = {"computer": JPEG, "phone": JPEG}
    seen: dict[str, Any] = {
        "pages": [{"page": "index.html", "title": "Bakery", "pictures": pictures}],
        "problems": [],
        "tried": 3,
        "skipped": [],
        "asked": 0,
    }

    def test_website(sent) -> dict[str, Any]:
        seen["asked"] += 1
        return seen

    monkeypatch.setattr(execution_client, "test_website", test_website)
    return seen


@pytest.fixture(autouse=True)
def bucket(monkeypatch) -> dict[str, bytes]:
    stored: dict[str, bytes] = {}

    def upload(key, content, size, content_type, *, replace=False) -> None:
        assert replace, "A job that runs twice would fail."
        assert content_type == "image/jpeg"
        stored[key] = content.read()

    monkeypatch.setattr(storage, "upload", upload)
    monkeypatch.setattr(storage, "delete", lambda keys: [stored.pop(key, None) for key in keys])
    monkeypatch.setattr(
        storage, "links", lambda keys, seconds: {key: f"https://s.test/{key}" for key in keys}
    )
    return stored


@pytest.fixture
def project() -> Project:
    owner = User.objects.create_user("ada@example.com")
    project = Project.objects.create(owner=owner, name="Bakery", goal="A site")
    files.create_text(project, "index.html", "<h1>Hi</h1>")
    return project


@pytest.fixture
def api(project) -> APIClient:
    client = APIClient()
    client.force_login(project.owner)
    return client


@pytest.fixture
def url(project) -> str:
    return f"/api/v1/projects/{project.pk}/tests"


def run_all() -> None:
    """Do everything that waits, such as a test, and then the clean-up that it leads to."""
    while job := Job.objects.filter(status=Job.Status.QUEUED).first():
        jobs.run(job.pk)


def tested(api, url) -> dict[str, Any]:
    response = api.post(url)
    assert response.status_code == 202, response.json()
    run_all()
    return api.get(url).json()["data"]


def checks(report: dict[str, Any]) -> dict[str, list[str]]:
    return {one["name"]: [p["message"] for p in one["problems"]] for one in report["checks"]}


def test_a_good_website_gets_a_report_with_pictures(api, url, project, bucket) -> None:
    assert api.get(url).json()["data"] == {"enabled": True, "latest": None, "report": None}
    data = tested(api, url)
    assert (data["latest"]["status"], data["latest"]["result"]) == ("succeeded", {"passed": True})
    report = data["report"]
    assert (report["passed"], report["outdated"], report["tried"]) == (True, False, 3)
    assert list(checks(report)) == ["files", "loading", "scripts", "phone", "controls"]
    assert all(one["done"] and not one["problems"] for one in report["checks"])
    run = TestRun.objects.get()
    assert report["pages"][0]["pictures"]["phone"] == (
        f"https://s.test/tests/{project.pk}/{run.pk}/1-phone.jpg"
    )
    assert set(bucket) == set(run.pictures)
    assert len(bucket) == 2


def test_problems_from_the_files_and_the_browser_are_in_one_report(
    api, url, project, browser
) -> None:
    files.create_text(project, "menu.html", '<img src="img/a.png?v=1"><a href="index.html">Up</a>')
    browser["problems"] = [
        problem("loading", "img/a.png did not load.", path="img/a.png"),
        problem("loading", "https://cdn.test/x.js did not load."),
        problem("scripts", "ReferenceError: x is not defined", path="app.js", line=3),
        problem("controls", "Pressing “Order” does not seem to do anything.", level="hint"),
    ]
    report = tested(api, url)["report"]
    assert not report["passed"]
    assert checks(report) == {
        "files": ["img/a.png?v=1 does not exist."],
        "loading": ["https://cdn.test/x.js did not load."],
        "scripts": ["ReferenceError: x is not defined"],
        "phone": [],
        "controls": ["Pressing “Order” does not seem to do anything."],
    }


def test_hints_alone_do_not_fail_a_website(api, url, browser) -> None:
    browser["problems"] = [problem("controls", "Nothing happens.", level="hint")]
    assert tested(api, url)["report"]["passed"]


def test_without_a_start_page_only_the_files_are_checked(api, url, project, browser) -> None:
    project.files.update(path="about.html")
    report = tested(api, url)["report"]
    assert not report["passed"]
    assert [one["name"] for one in report["checks"] if one["done"]] == ["files"]
    assert browser["asked"] == 0


def test_a_new_report_takes_the_place_of_the_old_one(api, url, project, bucket) -> None:
    tested(api, url)
    old = TestRun.objects.get()
    files.create_text(project, "a.css", "h1 {}")
    assert api.get(url).json()["data"]["report"]["outdated"]
    assert not tested(api, url)["report"]["outdated"]
    assert TestRun.objects.get().pk != old.pk
    assert set(bucket) == set(TestRun.objects.get().pictures)


def test_a_failed_test_keeps_the_report_before(api, url, monkeypatch) -> None:
    tested(api, url)

    def down(sent):
        raise execution_client.ExecutionServiceError("down")

    monkeypatch.setattr(execution_client, "test_website", down)
    api.post(url)
    for _ in range(3):
        jobs.run(Job.objects.get(kind="website.test", status=Job.Status.QUEUED).pk)
    data = api.get(url).json()["data"]
    assert data["latest"]["error"]["code"] == "temporarily_unavailable"
    assert data["report"]["passed"]


def test_only_one_test_at_a_time(api, url) -> None:
    first = api.post(url).json()["data"]["id"]
    assert api.post(url).json()["data"]["id"] == first
    key = {"HTTP_IDEMPOTENCY_KEY": "12345678"}
    run_all()
    second = api.post(url, **key).json()["data"]["id"]
    run_all()
    assert api.post(url, **key).json()["data"]["id"] == second != first


def test_pictures_are_not_taken_for_granted(api, url, browser, bucket) -> None:
    script = base64.b64encode(b"<script>").decode()
    browser["pages"][0]["pictures"] = {"computer": script, "phone": "no base64"}
    assert tested(api, url)["report"]["pages"][0]["pictures"] == {}
    assert bucket == {}


def test_a_report_without_storage(api, url, monkeypatch) -> None:
    def down(*args, **options):
        raise storage.StorageError("down")

    monkeypatch.setattr(storage, "upload", down)
    monkeypatch.setattr(storage, "links", down)
    report = tested(api, url)["report"]
    assert report["passed"]
    assert report["pages"][0]["pictures"] == {}


def test_deleting_a_project_deletes_the_pictures(api, url, project, bucket) -> None:
    tested(api, url)
    assert bucket
    files.delete_project(project)
    Job.objects.filter(kind="preview.close").delete()
    run_all()
    assert bucket == {}


def test_a_project_that_is_deleted_during_its_test(
    api, url, project, bucket, monkeypatch, browser
) -> None:
    def upload(key, content, size, content_type, *, replace=False) -> None:
        # The last moment: the clean-up of the project is already on its way.
        Project.objects.filter(pk=project.pk).delete()
        bucket[key] = content.read()

    monkeypatch.setattr(storage, "upload", upload)
    job_id = api.post(url).json()["data"]["id"]
    jobs.run(job_id)
    assert Job.objects.get(pk=job_id).error_code == "project_deleted"
    assert bucket
    run_all()
    assert bucket == {}


def test_who_may_test_what(api, url, project, settings) -> None:
    stranger = APIClient()
    assert stranger.post(url).status_code == 401
    stranger.force_login(User.objects.create_user("eve@example.com"))
    assert stranger.post(url).status_code == stranger.get(url).status_code == 404
    ProjectFile.objects.all().delete()
    assert api.post(url).json()["error"]["code"] == "no_files"
    settings.EXECUTION_SERVICE_URL = ""
    assert api.post(url).status_code == 503
    assert api.get(url).json()["data"]["enabled"] is False
