from django.test import override_settings


@override_settings(WEB_ORIGIN="http://localhost:3000")
def test_preflight_allows_all_methods_the_web_app_uses(client):
    r = client.options("/api/health/", HTTP_ORIGIN="http://localhost:3000")
    allowed = r["Access-Control-Allow-Methods"]
    for method in ("GET", "POST", "PUT", "PATCH", "DELETE"):
        assert method in allowed
    assert r["Access-Control-Allow-Credentials"] == "true"


@override_settings(WEB_ORIGIN="http://localhost:3000")
def test_other_origins_get_no_cors_headers(client):
    r = client.get("/api/health/", HTTP_ORIGIN="http://evil.example")
    assert "Access-Control-Allow-Origin" not in r
