import pytest
from django.core.cache import cache
from rest_framework.test import APIClient

from accounts.models import User
from workspaces.services import create_personal_workspace

PASSWORD = "Str0ng-pass-phrase-9"


@pytest.fixture(autouse=True)
def _clear_cache():
    cache.clear()


@pytest.fixture
def api():
    return APIClient()


def make_user(email: str) -> User:
    user = User.objects.create_user(username=email, email=email, password=PASSWORD)
    create_personal_workspace(user)
    return user


@pytest.fixture
def alice(db):
    return make_user("alice@example.com")


@pytest.fixture
def bob(db):
    return make_user("bob@example.com")
