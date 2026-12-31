import pytest
import redis
from django.core.cache.backends.locmem import LocMemCache
from rest_framework.test import APIClient

from apps.accounts.models import User

pytestmark = pytest.mark.django_db

EMAIL, PASSWORD = "ada@example.com", "correct-horse-battery"


@pytest.fixture
def api() -> APIClient:
    return APIClient()


@pytest.fixture
def user() -> User:
    return User.objects.create_user(EMAIL, PASSWORD)


def post(api: APIClient, action: str, **data):
    return api.post(f"/api/v1/auth/{action}", data, format="json")


def current(api: APIClient):
    return api.get("/api/v1/auth/session").json()["data"]["user"]


def test_register_signs_the_user_in(api) -> None:
    assert current(api) is None
    response = post(api, "register", email="Ada@Example.com", password=PASSWORD)
    assert response.status_code == 201
    assert current(api)["email"] == EMAIL
    assert PASSWORD not in response.content.decode()


def test_register_rejects_an_email_in_use_whatever_its_case(api, user) -> None:
    response = post(api, "register", email="ADA@example.com", password=PASSWORD)
    assert response.status_code == 400
    assert "already exists" in response.json()["error"]["details"]["email"][0]
    assert current(api) is None


@pytest.mark.parametrize("password", ["short", "1234567890123", "password123", "ada@example.com"])
def test_register_rejects_weak_passwords(api, password) -> None:
    response = post(api, "register", email=EMAIL, password=password)
    assert response.status_code == 400
    assert response.json()["error"]["details"]["password"]
    assert not User.objects.exists()


def test_register_cannot_grant_extra_rights(api) -> None:
    post(api, "register", email=EMAIL, password=PASSWORD, is_staff=True, is_superuser=True)
    user = User.objects.get()
    assert not user.is_staff and not user.is_superuser


def test_login_and_logout(api, user) -> None:
    assert post(api, "login", email="ADA@example.com", password=PASSWORD).status_code == 200
    assert current(api)["id"] == str(user.pk)
    assert post(api, "logout").status_code == 200
    assert current(api) is None


def test_wrong_password_and_unknown_email_look_the_same(api, user) -> None:
    wrong = post(api, "login", email=EMAIL, password="nope")
    unknown = post(api, "login", email="who@example.com", password="nope")
    assert wrong.status_code == unknown.status_code == 400
    assert wrong.json() == unknown.json()
    assert wrong.json()["error"]["code"] == "wrong_credentials"


def test_disabled_accounts_cannot_sign_in(api, user) -> None:
    User.objects.update(is_active=False)
    assert post(api, "login", email=EMAIL, password=PASSWORD).status_code == 400


def test_logout_needs_a_session(api) -> None:
    response = post(api, "logout")
    assert response.status_code == 401
    assert response.json()["error"]["code"] == "not_authenticated"


@pytest.mark.parametrize("action", ["login", "register"])
def test_requests_from_other_sites_are_rejected(user, action) -> None:
    api = APIClient(enforce_csrf_checks=True)
    response = post(api, action, email="new@example.com", password=PASSWORD)
    assert response.status_code == 403
    assert response.json()["error"]["code"] == "csrf_failed"

    api.get("/api/v1/auth/session")
    token = api.cookies["csrftoken"].value
    data = {"email": EMAIL if action == "login" else "new@example.com", "password": PASSWORD}
    url = f"/api/v1/auth/{action}"
    assert api.post(url, data, format="json", headers={"X-CSRFToken": token}).status_code < 300


def test_password_guessing_is_slowed_per_account(api, user) -> None:
    addresses = (f"10.0.0.{n}" for n in range(40))
    codes = [
        api.post(
            "/api/v1/auth/login",
            {"email": EMAIL, "password": "guess"},
            format="json",
            REMOTE_ADDR=address,
        ).status_code
        for address in addresses
    ]
    assert codes[:30] == [400] * 30
    assert set(codes[30:]) == {429}


def test_forged_address_header_is_ignored_unless_trusted(api, settings) -> None:
    def attempt(n: int) -> int:
        data = {"email": f"{n}@example.com", "password": "guess"}
        url = "/api/v1/auth/login"
        return api.post(url, data, format="json", HTTP_X_REAL_IP=f"1.1.1.{n}").status_code

    settings.TRUST_X_REAL_IP = False
    assert [attempt(n) for n in range(31)][-1] == 429
    settings.TRUST_X_REAL_IP = True
    assert attempt(99) == 400


def test_login_still_works_when_redis_is_down(api, user, monkeypatch) -> None:
    def down(*args, **kwargs):
        raise redis.ConnectionError

    monkeypatch.setattr(LocMemCache, "get", down)
    assert post(api, "login", email=EMAIL, password=PASSWORD).status_code == 200
