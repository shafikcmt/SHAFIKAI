from unittest import mock

import pytest
from django.test import Client


@pytest.mark.django_db
def test_health_ok_when_db_and_redis_up(client: Client) -> None:
    with mock.patch("core.health.check_redis", return_value=True):
        response = client.get("/api/health/")
    assert response.status_code == 200
    assert response.json() == {"status": "ok", "db": "ok", "redis": "ok"}


@pytest.mark.django_db
def test_health_degraded_when_redis_down(client: Client) -> None:
    with mock.patch("core.health.check_redis", return_value=False):
        response = client.get("/api/health/")
    assert response.status_code == 503
    assert response.json()["redis"] == "error"


@pytest.mark.django_db
def test_health_real_redis() -> None:
    """Uses the real REDIS_URL; CI provides a redis service."""
    from core.health import check_redis

    assert check_redis() is True
