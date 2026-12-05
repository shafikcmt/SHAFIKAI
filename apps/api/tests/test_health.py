import pytest
from django.urls import reverse


@pytest.mark.django_db
def test_health_ok(client):
    res = client.get(reverse("health"))
    assert res.status_code == 200
    assert res.json() == {"status": "ok", "db": "ok", "redis": "ok"}


@pytest.mark.django_db
def test_health_degraded_when_redis_down(client, monkeypatch):
    monkeypatch.setattr("core.views._check_redis", lambda: False)
    res = client.get(reverse("health"))
    assert res.status_code == 503
    assert res.json() == {"status": "degraded", "db": "ok", "redis": "error"}


def test_health_rejects_post(client):
    assert client.post("/api/health/").status_code == 405
