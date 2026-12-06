from unittest.mock import patch


def test_health_ok(client, db):
    with patch("core.views._check_redis", return_value="ok"):
        r = client.get("/api/health/")
    assert r.status_code == 200
    assert r.json() == {"status": "ok", "db": "ok", "redis": "ok", "migrations": "ok"}


def test_health_degraded_when_redis_down(client, db):
    with patch("core.views._check_redis", return_value="error"):
        r = client.get("/api/health/")
    assert r.status_code == 503
    assert r.json()["redis"] == "error"
