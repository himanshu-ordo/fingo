import json
from datetime import timedelta

import pytest
from django.utils import timezone
from rest_framework.test import APIClient

from apps.accounts.models import User
from apps.ai import generate
from apps.ai.models import Generation
from apps.ai.providers import base, mock
from apps.jobs import service as jobs
from apps.jobs.models import Job
from apps.projects.models import Project, ProjectFile

pytestmark = pytest.mark.django_db

PAGE = '<!doctype html><html><link rel="stylesheet" href="style.css"><h1>Hi</h1></html>'
GOOD = {"index.html": PAGE, "style.css": "h1 {}"}


class Scripted(base.AIProvider):
    """Gives prepared answers, one for each request."""

    name = "scripted"

    def __init__(self, *answers: dict | str | Exception) -> None:
        super().__init__("m1")
        self.answers = list(answers)
        self.prompts: list[base.Prompt] = []

    def generate(self, prompt, on_text) -> base.Answer:
        self.prompts.append(prompt)
        answer = self.answers.pop(0)
        if isinstance(answer, Exception):
            raise answer
        if isinstance(answer, dict):
            files = [{"path": path, "content": text} for path, text in answer.items()]
            answer = json.dumps({"summary": "A bakery site.", "plan": ["Menu"], "files": files})
        on_text(answer)
        return base.Answer(answer, self.model, input_tokens=10, output_tokens=20)

    def check(self) -> None: ...


@pytest.fixture(autouse=True)
def ai_settings(settings, monkeypatch) -> None:
    settings.AI_PROVIDER = "mock"
    monkeypatch.setattr(mock, "PAUSE_SECONDS", 0)


@pytest.fixture
def use(monkeypatch):
    def set_up(*answers) -> Scripted:
        provider = Scripted(*answers)
        monkeypatch.setattr(generate, "get_providers", lambda: [provider])
        return provider

    return set_up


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
    return Project.objects.create(owner=owner, name="Bakery", goal="A site for <b>bread</b>")


@pytest.fixture
def url(project) -> str:
    return f"/api/v1/projects/{project.pk}/generations"


def build(project: Project) -> Job:
    """Start a generation and let it run, as the worker would."""
    job = generate.start(project, project.owner)
    jobs.run(job.pk)
    job.refresh_from_db()
    return job


def saved(project: Project) -> dict[str, str]:
    return dict(project.files.values_list("path", "content"))


# Phase 5 integration test: a user enters a prompt and FINGO generates real files.
def test_a_goal_becomes_files(api, url, project) -> None:
    empty = {"enabled": True, "sent_to": None, "recent": []}
    assert api.get(url).json()["data"] == empty
    response = api.post(url)
    assert response.status_code == 202
    job = response.json()["data"]
    assert job["status"] == "queued"
    jobs.run(Job.objects.get().pk)

    done = api.get(f"/api/v1/jobs/{job['id']}").json()["data"]
    assert done["status"] == "succeeded", done
    assert done["result"]["files"] == ["css/style.css", "index.html", "js/script.js"]
    assert done["result"]["problems"] == []
    assert set(done["result"]["seconds"]) == set(generate.STAGES)
    assert [item["id"] for item in api.get(url).json()["data"]["recent"]] == [job["id"]]
    page = project.files.get(path="index.html")
    assert (page.content_type, page.version, page.size) == (
        "text/html",
        1,
        len(page.content.encode()),
    )
    assert "<h1>A site for ‹b›bread‹/b›</h1>" in page.content


def test_generations_are_private(api, url, project) -> None:
    api.post(url)
    stranger = APIClient()
    assert stranger.post(url).status_code == 401
    stranger.force_login(User.objects.create_user("grace@example.com"))
    assert stranger.post(url).status_code == 404
    assert stranger.get(url).status_code == 404
    assert Generation.objects.count() == 1


def test_one_generation_at_a_time_and_only_for_an_empty_project(api, url, project) -> None:
    key = {"Idempotency-Key": "click-0001"}
    first = api.post(url, headers=key).json()["data"]["id"]
    assert api.post(url).json()["data"]["id"] == first  # Still running.
    jobs.run(Job.objects.get().pk)
    again = api.post(url)
    assert (again.status_code, again.json()["error"]["code"]) == (409, "files_exist")
    # The same click, repeated after its answer was lost, still gets its job.
    assert api.post(url, headers=key).json()["data"]["id"] == first
    assert Job.objects.count() == Generation.objects.count() == 1


def test_building_can_be_switched_off(api, url, settings) -> None:
    settings.AI_PROVIDER = "gemini"
    assert api.get(url).json()["data"]["sent_to"] == "Google Gemini"
    settings.AI_PROVIDER = ""
    assert api.get(url).json()["data"]["enabled"] is False
    assert api.post(url).status_code == 503
    assert not Job.objects.exists()


def test_uploaded_images_can_be_used(project, use) -> None:
    ProjectFile.objects.create(
        project=project, path="images/a.png", storage_key="k", content_type="image/png", size=1
    )
    provider = use({"index.html": '<!doctype html><img src="images/a.png"></html>'})
    assert build(project).status == "succeeded"
    assert "images/a.png" in provider.prompts[0].messages[0].text
    assert len(provider.prompts) == 1


def test_mistakes_are_shown_to_the_ai_once(project, use) -> None:
    provider = use({"index.html": PAGE}, GOOD)
    job = build(project)
    assert (job.status, job.result["problems"]) == ("succeeded", [])
    assert saved(project) == GOOD
    repair = provider.prompts[1].messages
    assert [message.role for message in repair] == ["user", "assistant", "user"]
    assert "style.css does not exist" in repair[2].text
    generation = Generation.objects.get()
    assert (generation.requests, generation.input_tokens, generation.output_tokens) == (2, 20, 40)
    assert (generation.provider, generation.model) == ("scripted", "m1")


@pytest.mark.parametrize(
    "second",
    [{"../x.html": PAGE}, "nonsense", base.AIUnavailable("busy"), base.AIQuotaExceeded("x")],
)
def test_a_usable_site_is_kept_if_the_repair_fails(project, use, second) -> None:
    use({"index.html": PAGE}, second)
    job = build(project)
    assert job.status == "succeeded"
    assert saved(project) == {"index.html": PAGE}
    assert job.result["problems"][0]["message"] == "style.css does not exist."  # And says so.


def test_an_unsafe_answer_is_repaired_or_nothing_is_saved(project, use) -> None:
    use({**GOOD, "../evil.html": PAGE}, GOOD)
    assert build(project).status == "succeeded"
    assert saved(project) == GOOD


@pytest.mark.parametrize(
    ("answers", "code"),
    [
        (["nonsense", {**GOOD, "../evil.html": PAGE}], "ai_bad_output"),
        ([base.AIRefused("x")], "ai_refused"),
        ([base.AIQuotaExceeded("x")], "ai_quota"),
        ([base.AIMisconfigured("bad key")], "internal_error"),
    ],
)
def test_failures_save_nothing_and_can_be_started_again(project, use, answers, code) -> None:
    use(*answers)
    job = build(project)
    assert (job.status, job.error_code, job.attempts) == ("failed", code, 1)
    assert "bad key" not in job.error_message
    assert saved(project) == {}
    use(GOOD)
    assert build(project).status == "succeeded"


def test_a_busy_ai_is_tried_again_later(project, use) -> None:
    use(base.AIUnavailable("busy"), GOOD)
    job = build(project)
    assert job.status == "queued"
    assert "busy" in job.progress["line"]
    assert job.due_at > timezone.now() + timedelta(seconds=10)
    jobs.run(job.pk)
    job.refresh_from_db()
    assert (job.status, job.attempts) == ("succeeded", 2)


def test_another_model_helps_out_when_the_first_is_busy(project, monkeypatch) -> None:
    good = Scripted({"index.html": PAGE}, GOOD, GOOD)
    good.model = "m2"
    providers = [Scripted(base.AIQuotaExceeded("x")), Scripted(base.AIUnavailable("x")), good]
    providers[1].model = "m0"
    monkeypatch.setattr(generate, "get_providers", lambda: providers)
    job = build(project)
    assert (job.status, job.attempts) == ("succeeded", 1)
    assert Generation.objects.get().model == "m2"  # It also made the repair.
    assert saved(project) == GOOD

    # The next build does not wait for the busy ones again. They have no answers left, too.
    project.files.all().delete()
    assert build(project).status == "succeeded"
    assert len(good.prompts) == 3


@pytest.mark.parametrize(
    ("errors", "status"),
    [
        ([base.AIQuotaExceeded("x"), base.AIUnavailable("x")], "queued"),
        ([base.AIUnavailable("x"), base.AIQuotaExceeded("x")], "queued"),
        ([base.AIQuotaExceeded("x"), base.AIQuotaExceeded("x")], "failed"),
    ],
)
def test_no_model_answers(project, monkeypatch, errors, status) -> None:
    monkeypatch.setattr(generate, "get_providers", lambda: [Scripted(error) for error in errors])
    assert build(project).status == status


def test_a_worker_that_dies_after_saving_does_not_ask_the_ai_again(project, use) -> None:
    provider = use(GOOD)
    job = build(project)
    Job.objects.update(status="queued", due_at=timezone.now(), result=None, finished_at=None)
    jobs.run(job.pk)
    job.refresh_from_db()
    assert (job.status, job.result["files"]) == ("succeeded", ["index.html", "style.css"])
    assert len(provider.prompts) == 1


def test_files_added_meanwhile_are_not_overwritten(project, monkeypatch) -> None:
    mine = {"path": "Index.html", "content": "mine", "content_type": "text/html", "size": 4}

    class Slow(Scripted):
        def generate(self, prompt, on_text) -> base.Answer:
            project.files.create(**mine)
            return super().generate(prompt, on_text)

    provider = Slow(GOOD)
    monkeypatch.setattr(generate, "get_providers", lambda: [provider])
    job = generate.start(project, project.owner)
    jobs.run(job.pk)
    job.refresh_from_db()
    assert job.error_code == "files_exist"
    assert saved(project) == {"Index.html": "mine"}

    # Files that were there before it started even save the request to the AI.
    project.files.all().delete()
    job = generate.start(project, project.owner)
    project.files.create(**mine)
    jobs.run(job.pk)
    job.refresh_from_db()
    assert job.error_code == "files_exist"
    assert len(provider.prompts) == 1


def test_a_project_deleted_meanwhile(project, use, monkeypatch) -> None:
    use(GOOD, GOOD)
    job = generate.start(project, project.owner)
    real = generate._ask

    def ask_and_delete(*args):
        site = real(*args)
        Project.objects.all().delete()
        return site

    monkeypatch.setattr(generate, "_ask", ask_and_delete)
    jobs.run(job.pk)
    job.refresh_from_db()
    assert job.error_code == "project_deleted"
    assert not ProjectFile.objects.exists()


def test_progress_is_visible_while_it_runs(project, use, monkeypatch) -> None:
    use({"index.html": PAGE}, GOOD)
    seen = []
    real = jobs.report

    def report(job, progress) -> None:
        real(job, progress)
        seen.append(tuple(Job.objects.get().progress[name] for name in ("stage", "line")))

    monkeypatch.setattr(jobs, "report", report)
    build(project)
    assert seen == [
        ("understanding", "Reading your goal"),
        ("writing", "Writing index.html"),
        ("checking", "Checking the files"),
        ("checking", "Fixing 1 problem"),
    ]
