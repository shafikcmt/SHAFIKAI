import pytest
from django.core.cache import cache
from rest_framework.test import APIClient

from accounts.services import create_user

PASSWORD = "Strong-Pass-2026!"


@pytest.fixture(autouse=True)
def _clear_cache():
    cache.clear()
    yield
    cache.clear()


@pytest.fixture
def api() -> APIClient:
    return APIClient()


@pytest.fixture
def make_user(db):
    def _make(email: str = "rahim@example.com", name: str = "Rahim"):
        return create_user(name=name, email=email, password=PASSWORD)

    return _make
