import pytest
from django.db import IntegrityError, transaction
from rest_framework.test import APIClient

from apps.accounts.models import User
from apps.core import storage
from apps.jobs import service as jobs
from apps.jobs.models import Job
from apps.projects import files, paths, snapshots
from apps.projects.models import Project, ProjectFile, Snapshot, SnapshotFile, SnapshotText

pytestmark = pytest.mark.django_db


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
    return f"/api/v1/projects/{project.pk}/snapshots"


def write(project: Project, path: str, content: str) -> ProjectFile:
    file = project.files.filter(path=path).first()
    if file:
        return files.update(project, file.pk, version=file.version, content=content)
    return files.create_text(project, path, content)


def asset(project: Project, path: str = "images/a.png", size: int = 5) -> ProjectFile:
    file = ProjectFile(project=project, path=path, content_type="image/png", size=size)
    file.storage_key = f"{project.pk}/{file.pk}"
    file.save()
    return file


def texts(project: Project) -> dict[str, str]:
    return dict(project.files.values_list("path", "content"))


def deleted_objects() -> list[str]:
    return [key for job in Job.objects.filter(kind="storage.delete") for key in job.payload["keys"]]


def test_save_edit_and_go_back(api, url, project) -> None:
    page = write(project, "index.html", "one")
    same = write(project, "same.css", "")
    write(project, "old.txt", "old")
    first = api.post(url).json()["data"]
    assert (first["number"], first["kind"], first["files"], first["current"]) == (
        1,
        "saved",
        3,
        True,
    )

    write(project, "index.html", "two")
    write(project, "new.html", "new")
    files.delete(project, project.files.get(path="old.txt").pk)
    detail = api.get(f"{url}/{first['id']}").json()["data"]
    assert detail["current"] is False
    assert detail["changes"] == {
        "added": ["old.txt"], "changed": ["index.html"], "removed": ["new.html"]
    }  # fmt: skip

    response = api.post(f"{url}/{first['id']}/restore")
    assert (response.status_code, response.json()["data"]["current"]) == (200, True)
    assert texts(project) == {"index.html": "one", "same.css": "", "old.txt": "old"}
    page.refresh_from_db()
    assert page.version == 3  # An editor that still has version 2 open cannot overwrite it.
    assert project.files.get(path="same.css").version == same.version

    # What was there before is a version as well, so going back can be undone.
    kinds = [(one["number"], one["kind"], one["current"]) for one in api.get(url).json()["data"]]
    assert kinds == [(2, "before_restore", False), (1, "saved", True)]
    snapshots.restore(project, project.snapshots.get(number=2).pk)
    assert texts(project) == {"index.html": "two", "same.css": "", "new.html": "new"}
    assert project.snapshots.count() == 2


def test_the_same_files_are_one_version_and_the_same_text_is_stored_once(api, url, project) -> None:
    write(project, "a.html", "same")
    write(project, "b.html", "same")
    first = api.post(url).json()["data"]
    assert api.post(url).json()["data"]["id"] == first["id"]
    write(project, "c.html", "new")
    api.post(url)
    assert (Snapshot.objects.count(), SnapshotFile.objects.count()) == (2, 5)
    assert SnapshotText.objects.count() == 2


def test_a_version_never_changes(project) -> None:
    file = write(project, "index.html", "é one")
    snapshot = snapshots.save(project)
    write(project, "index.html", "two")
    files.update(project, file.pk, version=2, path="home.html")
    files.delete(project, file.pk)
    kept = snapshot.files.select_related("text").get()
    assert (kept.path, kept.text.content, kept.size) == ("index.html", "é one", 6)


def test_an_empty_project_has_nothing_to_save(api, url) -> None:
    assert api.post(url).status_code == 400
    assert api.get(url).json()["data"] == []


def test_versions_are_private(api, url, project) -> None:
    write(project, "index.html", "x")
    one = f"{url}/{api.post(url).json()['data']['id']}"
    stranger = APIClient()
    assert stranger.get(url).status_code == 401
    stranger.force_login(User.objects.create_user("grace@example.com"))
    for call in (stranger.get, stranger.post):
        assert call(url).status_code == 404
    for call in (stranger.get, stranger.delete):
        assert call(one).status_code == 404
    assert stranger.post(f"{one}/restore").status_code == 404
    # A version of one project does not work in another one of the same person.
    other = Project.objects.create(owner=project.owner, name="Other", goal="x")
    assert api.post(one.replace(str(project.pk), str(other.pk)) + "/restore").status_code == 404
    assert Snapshot.objects.count() == 1


def test_an_image_stays_in_storage_while_a_version_has_it(project) -> None:
    image = asset(project)
    first = snapshots.save(project)
    files.delete(project, image.pk)
    assert deleted_objects() == []
    snapshots.restore(project, first.pk)
    assert project.files.get().storage_key == image.storage_key

    files.delete(project, project.files.get().pk)
    write(project, "index.html", "x")
    snapshots.delete(project, first.pk)
    assert deleted_objects() == [image.storage_key]
    assert SnapshotText.objects.count() == 0


def test_deleting_a_project_deletes_images_that_only_a_version_has(project) -> None:
    image, still = asset(project), asset(project, "images/b.png")
    write(project, "index.html", "x")
    snapshots.save(project)
    files.delete(project, image.pk)
    files.delete_project(project)
    assert sorted(deleted_objects()) == sorted([image.storage_key, still.storage_key])
    assert not SnapshotText.objects.exists()


def test_images_in_versions_count_for_the_limit_once(project, monkeypatch) -> None:
    monkeypatch.setattr(paths, "MAX_OWNER_ASSET_BYTES", 10)
    image = asset(project, size=6)
    snapshots.save(project)
    files._check_room(project, "images/b.png", 4)
    files.delete(project, image.pk)
    with pytest.raises(files.ValidationError):
        files._check_room(project, "images/b.png", 5)


def test_old_versions_make_room_and_saved_ones_go_last(project, monkeypatch) -> None:
    monkeypatch.setattr(snapshots, "MAX_SNAPSHOTS", 3)
    for number, kind in enumerate(["saved", "changed", "changed", "changed", "changed"]):
        write(project, "index.html", str(number))
        snapshots.take(project, kind)
    assert list(project.snapshots.values_list("number", flat=True)) == [5, 4, 1]
    assert SnapshotText.objects.count() == 3

    # Going back to the oldest one does not remove it on the way.
    write(project, "index.html", "now")
    snapshots.restore(project, project.snapshots.get(number=1).pk)
    assert texts(project) == {"index.html": "0"}
    assert list(project.snapshots.values_list("number", flat=True)) == [6, 5, 1]


def test_versions_have_a_limited_size_together(project, monkeypatch) -> None:
    monkeypatch.setattr(snapshots, "MAX_TEXT_BYTES", 25)
    for letter in "abcd":
        write(project, "index.html", letter * 10)
        snapshots.save(project)
    assert list(project.snapshots.values_list("number", flat=True)) == [4, 3]


def test_a_name_that_changed_only_in_case(project) -> None:
    file = write(project, "About.html", "x")
    first = snapshots.save(project)
    files.update(project, file.pk, version=1, path="about.html")
    snapshots.restore(project, first.pk)
    assert texts(project) == {"About.html": "x"}


def test_a_file_where_a_folder_was(project) -> None:
    file = write(project, "a.html", "x")
    first = snapshots.save(project)
    files.delete(project, file.pk)
    write(project, "a.html/b.html", "y")
    snapshots.restore(project, first.pk)
    assert texts(project) == {"a.html": "x"}


def test_the_database_refuses_a_file_that_is_nowhere(project) -> None:
    write(project, "index.html", "x")
    snapshot = snapshots.save(project)
    with pytest.raises(IntegrityError), transaction.atomic():
        SnapshotFile.objects.create(snapshot=snapshot, path="b", content_type="x", size=0)


def test_storage_is_only_told_after_everything_is_saved(project, monkeypatch) -> None:
    """The job is part of the transaction, so a rollback keeps the image."""
    image = asset(project)
    snapshot = snapshots.save(project)
    files.delete(project, image.pk)
    monkeypatch.setattr(jobs, "send", lambda job_id: True)
    monkeypatch.setattr(storage, "delete", lambda keys: pytest.fail("too early"))
    with pytest.raises(RuntimeError), transaction.atomic():
        snapshots.delete(project, snapshot.pk)
        raise RuntimeError
    assert snapshot.files.exists()
    assert deleted_objects() == []
