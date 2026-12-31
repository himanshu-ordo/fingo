import pytest
from django.contrib.auth import authenticate
from django.db import IntegrityError, transaction

from apps.accounts.models import User

pytestmark = pytest.mark.django_db


def test_email_is_the_login_and_ignores_case() -> None:
    user = User.objects.create_user("Ada@Example.COM", "a-long-passphrase")
    assert user.email == "ada@example.com"
    assert authenticate(username="ADA@example.com", password="a-long-passphrase") == user


def test_database_rejects_the_same_email_in_another_case() -> None:
    User.objects.create_user("ada@example.com")
    with pytest.raises(IntegrityError), transaction.atomic():
        User.objects.create(email="ADA@example.com")


def test_email_is_required() -> None:
    with pytest.raises(ValueError, match="email"):
        User.objects.create_user("  ")
