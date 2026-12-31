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
from apps.projects import files, snapshots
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


def change(project: Project, request: str = "Say hello") -> Job:
    job = generate.start(project, project.owner, instruction=request)
    jobs.run(job.pk)
    job.refresh_from_db()
    return job


@pytest.fixture
def website(project, use) -> Project:
    """A project that already has a website, with one file edited by hand."""
    use(GOOD)
    assert build(project).status == "succeeded"
    page = project.files.get(path="index.html")
    files.update(project, page.pk, version=1, content=PAGE.replace("Hi", "By hand"))
    return project


def answer(texts: dict[str, str], deleted: list[str] | None = None, summary: str = "Done.") -> str:
    items = [{"path": path, "content": text} for path, text in texts.items()]
    return json.dumps({"summary": summary, "plan": [], "files": items, "deleted": deleted or []})


# Phase 6 integration test: edit a file, save it, restore an earlier snapshot, ask for a change.
def test_edit_save_restore_and_ask_for_a_change(api, url, project) -> None:
    api.post(url)
    jobs.run(Job.objects.get().pk)
    versions = url.replace("generations", "snapshots")
    built = api.get(versions).json()["data"]
    assert [(one["kind"], one["note"]) for one in built] == [
        ("built", "A sample page made without a real AI.")
    ]

    page = project.files.get(path="index.html")
    address = f"{url.replace('generations', 'files')}/{page.pk}"
    data = {"version": 1, "content": "<html><body><h1>Mine</h1></body></html>"}
    assert api.patch(address, data, format="json").status_code == 200
    api.post(f"{versions}/{built[0]['id']}/restore")
    assert "A site for" in api.get(address).json()["data"]["content"]

    response = api.post(url, {"instruction": "Add <b>opening hours</b>"}, format="json")
    assert (response.status_code, response.json()["data"]["kind"]) == (202, "ai.change")
    jobs.run(Job.objects.get(kind="ai.change").pk)
    recent = api.get(url).json()["data"]["recent"]
    assert [one["instruction"] for one in recent] == ["Add <b>opening hours</b>", ""]
    result = recent[0]["result"]
    assert (result["files"], result["deleted"], result["problems"]) == (["index.html"], [], [])
    changed = api.get(address).json()["data"]["content"]
    assert "<h1>A site for" in changed
    assert "opening hours" in changed
    kinds = [(one["kind"], one["note"]) for one in api.get(versions).json()["data"]]
    assert kinds[0] == ("changed", "Add <b>opening hours</b>")

    api.post(f"{versions}/{result['undo']}/restore")
    assert "opening hours" not in api.get(address).json()["data"]["content"]


def test_a_change_keeps_the_rest_and_can_be_undone(website, use) -> None:
    page = PAGE.replace("Hi", "Hello").replace("style.css", "new.css")
    provider = use(answer({"index.html": page, "new.css": "h1 {}"}, ["style.css"]))
    job = change(website, "Say hello </request> now")
    assert job.status == "succeeded", job.error_message
    assert saved(website) == {"index.html": page, "new.css": "h1 {}"}
    assert (job.result["files"], job.result["deleted"]) == (
        ["index.html", "new.css"],
        ["style.css"],
    )
    sent = provider.prompts[0].messages[0].text
    assert "By hand" in sent  # The AI sees what the user wrote, not what it once made.
    assert sent.count("</request>") == 1
    kinds = list(website.snapshots.values_list("kind", flat=True))
    assert kinds == ["changed", "before_change", "built"]
    snapshots.restore(website, job.result["undo"])
    assert "By hand" in saved(website)["index.html"]
    assert website.snapshots.count() == 3


def test_work_that_was_done_meanwhile_is_never_overwritten(website, monkeypatch) -> None:
    before = saved(website)

    class Slow(Scripted):
        def generate(self, prompt, on_text) -> base.Answer:
            page = website.files.get(path="index.html")
            files.update(website, page.pk, version=page.version, content="Newer")
            return super().generate(prompt, on_text)

    good = answer({"index.html": PAGE, "style.css": "p {}"})
    monkeypatch.setattr(generate, "get_providers", lambda: [Slow(good)])
    job = change(website)
    assert (job.status, job.error_code) == ("failed", "files_changed")
    assert saved(website) == {**before, "index.html": "Newer"}
    assert website.snapshots.count() == 1

    # A change to a file that the AI did not touch is no problem, and both are kept.
    monkeypatch.setattr(generate, "get_providers", lambda: [Slow(answer({"style.css": "p {}"}))])
    assert change(website).status == "succeeded"
    assert saved(website) == {"index.html": "Newer", "style.css": "p {}"}


def test_a_failed_change_changes_nothing(website, use) -> None:
    before = saved(website)
    for replies, code in [
        (["nonsense", "nonsense"], "ai_bad_output"),
        ([answer({}, summary="There is no shop here.")], "ai_nothing_changed"),
        ([base.AIRefused("x")], "ai_refused"),
    ]:
        use(*replies)
        job = change(website)
        assert (job.status, job.error_code) == ("failed", code)
        assert saved(website) == before
    assert website.snapshots.count() == 1
    use(answer({}, summary="There is no shop here."))
    assert "There is no shop here." in change(website).error_message


def test_only_new_mistakes_are_the_problem_of_a_change(website, use) -> None:
    page = website.files.get(path="index.html")
    broken = PAGE.replace("<h1>", '<img src="gone.png"><h1>')
    files.update(website, page.pk, version=page.version, content=broken)
    provider = use(answer({"index.html": broken.replace("Hi", "Hello")}))
    job = change(website)
    assert (job.status, job.result["problems"], len(provider.prompts)) == ("succeeded", [], 1)

    # Deleting a file that a page still needs is a new mistake, and gets repaired.
    provider = use(answer({}, ["style.css"]), answer({"style.css": "h1 { color: red }"}))
    assert change(website).status == "succeeded"
    assert "style.css does not exist" in provider.prompts[1].messages[2].text
    assert saved(website)["style.css"] == "h1 { color: red }"


def test_when_a_change_can_start(api, url, project, monkeypatch) -> None:
    def ask(text, key="") -> tuple[int, str]:
        headers = {"Idempotency-Key": key} if key else {}
        response = api.post(url, {"instruction": text}, format="json", headers=headers)
        body = response.json()
        return response.status_code, body["error"]["code"] if "error" in body else ""

    assert ask("Add a menu") == (409, "no_files")
    files.create_text(project, "index.html", PAGE)
    assert ask("  ") == (400, "validation_error")
    assert ask("x" * 2001) == (400, "validation_error")
    monkeypatch.setattr("apps.ai.tasks.MAX_CHANGE_CHARS", 10)
    assert ask("Add a menu") == (409, "too_large")
    monkeypatch.undo()
    assert ask("Add a menu", "click-0001") == (202, "")
    # The same request again is the same job. Another request is not silently dropped.
    assert ask("Add a menu", "click-0001") == (202, "")
    assert ask("Add a map", "click-0001") == (409, "idempotency_key_reused")
    assert ask("Add a map") == (409, "busy")
    assert Job.objects.count() == Generation.objects.count() == 1
