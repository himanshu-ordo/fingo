import uuid

import pytest
from rest_framework.test import APIClient

from apps.accounts.models import User
from apps.projects.models import Project

pytestmark = pytest.mark.django_db

URL = "/api/v1/projects"


def signed_in(email: str) -> tuple[APIClient, User]:
    user = User.objects.create_user(email)
    api = APIClient()
    api.force_login(user)
    return api, user


@pytest.fixture
def ada() -> tuple[APIClient, User]:
    return signed_in("ada@example.com")


def test_create_view_list_and_delete(ada) -> None:
    api, user = ada
    created = api.post(URL, {"name": " Bakery ", "goal": "A site for my bakery"}, format="json")
    assert created.status_code == 201
    project = created.json()["data"]
    assert project["name"] == "Bakery"
    assert Project.objects.get().owner == user

    assert api.get(f"{URL}/{project['id']}").json()["data"] == project
    listing = api.get(URL).json()
    assert listing["data"] == [project]
    assert listing["meta"] == {"count": 1, "page": 1, "pages": 1}

    assert api.delete(f"{URL}/{project['id']}").status_code == 204
    assert api.get(f"{URL}/{project['id']}").status_code == 404


def test_projects_belong_to_one_person(ada) -> None:
    api, _ = ada
    _, grace = signed_in("grace@example.com")
    theirs = Project.objects.create(owner=grace, name="Private", goal="Secret plans")

    assert api.get(URL).json()["data"] == []
    for method in (api.get, api.delete):
        response = method(f"{URL}/{theirs.pk}")
        missing = method(f"{URL}/{uuid.uuid4()}")
        assert response.status_code == 404
        assert response.json() == missing.json()
    assert Project.objects.filter(pk=theirs.pk).exists()


def test_owner_cannot_be_chosen_by_the_client(ada) -> None:
    api, user = ada
    _, grace = signed_in("grace@example.com")
    api.post(URL, {"name": "X", "goal": "Y", "owner": str(grace.pk)}, format="json")
    assert Project.objects.get().owner == user


@pytest.mark.parametrize(
    ("data", "field"),
    [
        ({"name": "", "goal": "x"}, "name"),
        ({"name": "x" * 81, "goal": "x"}, "name"),
        ({"name": "x", "goal": "  "}, "goal"),
        ({"name": "x", "goal": "x" * 4001}, "goal"),
        ({"name": "x"}, "goal"),
    ],
)
def test_invalid_projects_are_rejected(ada, data, field) -> None:
    api, _ = ada
    response = api.post(URL, data, format="json")
    assert response.status_code == 400
    assert field in response.json()["error"]["details"]


def test_list_is_newest_first_and_paged(ada, django_assert_max_num_queries) -> None:
    api, user = ada
    for n in range(25):
        Project.objects.create(owner=user, name=f"P{n}", goal="x")
    with django_assert_max_num_queries(4):
        first = api.get(URL).json()
    assert [p["name"] for p in first["data"]][:2] == ["P24", "P23"]
    assert len(first["data"]) == 20
    assert first["meta"] == {"count": 25, "page": 1, "pages": 2}
    assert len(api.get(URL, {"page": 2}).json()["data"]) == 5
    assert api.get(URL, {"page": 3}).status_code == 404


@pytest.mark.parametrize("path", [URL, f"{URL}/{uuid.uuid4()}"])
def test_signed_out_visitors_get_401(path) -> None:
    assert APIClient().get(path).status_code == 401


def test_creating_needs_a_csrf_token() -> None:
    api = APIClient(enforce_csrf_checks=True)
    api.force_login(User.objects.create_user("ada@example.com"))
    response = api.post(URL, {"name": "X", "goal": "Y"}, format="json")
    assert response.status_code == 403
    assert not Project.objects.exists()
