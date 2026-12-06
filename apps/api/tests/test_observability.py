import gzip
import json
import threading
import time
from http.server import BaseHTTPRequestHandler, HTTPServer

import pytest
from django.core.cache import cache

from core import observability
from core.tasks import heartbeat

pytestmark = pytest.mark.django_db


def test_before_send_removes_bodies_cookies_tokens_and_user():
    event = {
        "request": {
            "url": "https://api.example.com/api/auth/login/",
            "data": {"email": "a@b.c", "password": "hunter2"},
            "cookies": {"sessionid": "abc"},
            "query_string": "token=reset-me",
            "headers": {
                "Authorization": "Bearer sdt_abcdefghij",
                "X-CSRFToken": "t",
                "Accept": "x",
            },
        },
        "user": {"email": "a@b.c", "ip_address": "1.2.3.4"},
        "message": "failed with key sk-live_1234567890abcdef",
        "extra": {"invite_code": "zzz", "note": "ok"},
    }
    out = observability.before_send(event, {})
    flat = json.dumps(out)
    for secret in (
        "hunter2",
        "abc",
        "reset-me",
        "sdt_abcdefghij",
        "sk-live_1234567890abcdef",
        "zzz",
        "a@b.c",
    ):
        assert secret not in flat, secret
    assert out["request"]["headers"]["Accept"] == "x"
    assert "user" not in out


def test_init_is_a_noop_without_dsn():
    assert observability.init("") is False


def test_real_sdk_sends_a_scrubbed_event_to_a_collector():
    """Boots the real Sentry SDK against a local fake collector and checks what leaves the process."""
    sentry_sdk = pytest.importorskip("sentry_sdk")
    received = []

    class H(BaseHTTPRequestHandler):
        def do_POST(self):
            raw = self.rfile.read(int(self.headers["Content-Length"]))
            if raw[:2] == b"\x1f\x8b":  # the SDK gzips envelopes
                raw = gzip.decompress(raw)
            received.append(raw.decode(errors="replace"))
            self.send_response(200)
            self.end_headers()
            self.wfile.write(b"{}")

        def log_message(self, *a):
            pass

    srv = HTTPServer(("127.0.0.1", 0), H)
    threading.Thread(target=srv.serve_forever, daemon=True).start()
    try:
        client = sentry_sdk.get_client()
        assert observability.init(f"http://key@127.0.0.1:{srv.server_port}/1", "test") is True
        sentry_sdk.set_user({"email": "victim@example.com"})
        try:
            raise RuntimeError("boom password=hunter2")
        except RuntimeError:
            sentry_sdk.capture_exception()
        sentry_sdk.flush(5)
        deadline = time.time() + 5
        while not received and time.time() < deadline:
            time.sleep(0.05)
    finally:
        sentry_sdk.get_client().close()
        srv.shutdown()
        del client
    body = "\n".join(received)
    assert "RuntimeError" in body and "boom" in body
    assert "victim@example.com" not in body


def test_health_reports_stale_worker_only_when_required(api, settings):
    cache.delete("worker-heartbeat")
    assert api.get("/api/health/").status_code == 200  # not required (dev/CI default)
    settings.HEALTH_REQUIRE_WORKER = True
    r = api.get("/api/health/")
    assert (
        r.status_code == 503 and r.json()["worker"] == "stale" and r.json()["status"] == "degraded"
    )
    heartbeat()
    r = api.get("/api/health/")
    assert r.status_code == 200 and r.json()["worker"] == "ok"
    cache.set("worker-heartbeat", time.time() - 1000, 600)
    assert api.get("/api/health/").status_code == 503


def test_health_flags_pending_migrations(api, monkeypatch):
    from core import views

    assert api.get("/api/health/").json()["migrations"] == "ok"
    monkeypatch.setattr(views, "_check_migrations", lambda: "pending")
    r = api.get("/api/health/")
    assert r.status_code == 503 and r.json()["migrations"] == "pending"


def test_unhandled_errors_are_logged_to_stderr(api, caplog, monkeypatch):
    from core import views

    monkeypatch.setattr(views, "_check_db", lambda: (_ for _ in ()).throw(RuntimeError("kaboom")))
    api.raise_request_exception = False
    with caplog.at_level("ERROR"):
        r = api.get("/api/health/")
    assert r.status_code == 500
    assert any(
        "kaboom" in (rec.exc_text or rec.getMessage() or "") or rec.exc_info
        for rec in caplog.records
    )
