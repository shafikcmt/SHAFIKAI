from datetime import timedelta
from urllib.parse import parse_qs, urlsplit

import pytest
from django.utils import timezone
from rest_framework.test import APIClient

from agents.device_actions import validate
from agents.models import Approval, ApprovalStatus
from audit.models import AuditEvent
from licenses.models import AuthCode, Device
from licenses.services import s256
from workspaces.models import Membership, Workspace

pytestmark = pytest.mark.django_db

VERIFIER = "v" * 50
REDIRECT = "http://127.0.0.1:53682/callback"


@pytest.fixture
def ws(alice):
    return Workspace.objects.for_user(alice).get()


@pytest.fixture
def web(alice):
    c = APIClient()
    c.force_authenticate(alice)
    return c


def authorize(web, ws, verifier=VERIFIER, redirect=REDIRECT, state="state-1234"):
    return web.post(
        "/api/desktop/authorize/",
        {
            "workspace_id": str(ws.id),
            "redirect_uri": redirect,
            "code_challenge": s256(verifier),
            "state": state,
        },
        format="json",
    )


def get_code(web, ws, **kw):
    r = authorize(web, ws, **kw)
    assert r.status_code == 200, r.content
    q = parse_qs(urlsplit(r.json()["redirect"]).query)
    return q["code"][0], q["state"][0]


def exchange(code, verifier=VERIFIER, name="My PC"):
    return APIClient().post(
        "/api/desktop/token/",
        {"code": code, "code_verifier": verifier, "device_name": name},
        format="json",
    )


def activate(web, ws):
    code, _ = get_code(web, ws)
    r = exchange(code)
    assert r.status_code == 201, r.content
    client = APIClient()
    client.credentials(HTTP_AUTHORIZATION=f"Bearer {r.json()['token']}")
    return client, r.json()


def test_pkce_flow_activates_device_and_token_is_stored_hashed(web, ws):
    code, state = get_code(web, ws)
    assert state == "state-1234"
    r = exchange(code)
    assert r.status_code == 201
    body = r.json()
    device = Device.objects.get()
    assert body["token"].startswith("sdt_") and device.token_hash != body["token"]
    assert AuthCode.objects.get().code_hash != code
    assert AuditEvent.objects.filter(action="device.activated", workspace=ws).exists()
    client = APIClient()
    client.credentials(HTTP_AUTHORIZATION=f"Bearer {body['token']}")
    me = client.get("/api/desktop/me/").json()
    assert me["workspace"]["id"] == str(ws.id) and me["email"] == "alice@example.com"


def test_code_is_single_use(web, ws):
    code, _ = get_code(web, ws)
    assert exchange(code).status_code == 201
    assert exchange(code).status_code == 400


def test_wrong_verifier_fails_and_burns_the_code(web, ws):
    code, _ = get_code(web, ws)
    assert exchange(code, verifier="w" * 50).status_code == 400
    assert exchange(code).status_code == 400  # cannot retry after a failed guess
    assert Device.objects.count() == 0


def test_expired_code_rejected(web, ws):
    code, _ = get_code(web, ws)
    AuthCode.objects.update(expires_at=timezone.now() - timedelta(seconds=1))
    assert exchange(code).status_code == 400


@pytest.mark.parametrize(
    "uri",
    [
        "https://evil.example/callback",
        "http://localhost:53682/callback",
        "http://127.0.0.1:80/callback",
        "http://127.0.0.1:53682/other",
        "http://127.0.0.1:53682/callback?x=1",
        "http://127.0.0.1.evil.example:53682/callback",
        "http://user@127.0.0.1:53682/callback",
        "myapp://callback",
    ],
)
def test_redirect_uri_must_be_loopback(web, ws, uri):
    assert authorize(web, ws, redirect=uri).status_code == 400
    assert AuthCode.objects.count() == 0


def test_bad_challenge_rejected(web, ws):
    r = web.post(
        "/api/desktop/authorize/",
        {
            "workspace_id": str(ws.id),
            "redirect_uri": REDIRECT,
            "code_challenge": "short",
            "state": "state-1234",
        },
        format="json",
    )
    assert r.status_code == 400


def test_authorize_requires_login_and_membership(ws, bob):
    anon = APIClient()
    assert authorize(anon, ws).status_code in (401, 403)
    other = APIClient()
    other.force_authenticate(bob)
    assert authorize(other, ws).status_code == 404  # no existence leak


def test_viewer_cannot_authorize(web, ws, bob):
    Membership.objects.create(workspace=ws, user=bob, role="viewer")
    v = APIClient()
    v.force_authenticate(bob)
    assert authorize(v, ws).status_code == 403


def test_device_limit_enforced_on_plan_and_revoke_frees_a_slot(web, ws):
    client, _ = activate(web, ws)  # free plan = 1 device
    r = authorize(web, ws)
    assert r.status_code == 403 and r.json()["code"] == "device_limit"
    # Race: a code issued earlier must not bypass the limit at exchange time.
    Device.objects.update(revoked_at=timezone.now())
    code, _ = get_code(web, ws)
    Device.objects.update(revoked_at=None)
    assert exchange(code).status_code == 403
    Device.objects.update(revoked_at=timezone.now())
    assert exchange(get_code(web, ws)[0]).status_code == 201
    assert client.get("/api/desktop/me/").status_code == 401  # old device was revoked


def test_limits_follow_the_plan(web, ws):
    Workspace.objects.filter(pk=ws.pk).update(plan="pro")
    for _ in range(5):
        assert exchange(get_code(web, ws)[0]).status_code == 201
    assert authorize(web, ws).status_code == 403


def test_revoke_from_web_blocks_device_and_is_admin_only(web, ws, bob):
    client, body = activate(web, ws)
    url = f"/api/workspaces/{ws.id}/devices/{body['device_id']}/"
    Membership.objects.create(workspace=ws, user=bob, role="member")
    m = APIClient()
    m.force_authenticate(bob)
    assert m.delete(url).status_code == 403
    assert web.delete(url).status_code == 204
    assert client.get("/api/desktop/me/").status_code == 401
    assert AuditEvent.objects.filter(action="device.revoked", workspace=ws).exists()
    listing = web.get(f"/api/workspaces/{ws.id}/devices/").json()
    assert listing["limit"] == 1 and listing["active"] == 0
    assert listing["devices"][0]["revoked_at"] is not None


def test_device_logout_revokes_itself(web, ws):
    client, _ = activate(web, ws)
    assert client.post("/api/desktop/logout/").status_code == 204
    assert client.get("/api/desktop/me/").status_code == 401


def test_removed_member_device_stops_working(web, ws, alice):
    client, _ = activate(web, ws)
    Membership.objects.filter(workspace=ws, user=alice).update(role="viewer")
    assert client.get("/api/desktop/me/").status_code == 401


def test_device_endpoints_reject_missing_garbage_and_session_auth(web, ws):
    assert APIClient().get("/api/desktop/me/").status_code in (401, 403)
    bad = APIClient()
    bad.credentials(HTTP_AUTHORIZATION="Bearer sdt_nope")
    assert bad.get("/api/desktop/me/").status_code == 401
    from tests.conftest import PASSWORD

    session = APIClient()  # a real session cookie, not force_authenticate
    assert session.login(username="alice@example.com", password=PASSWORD)
    assert session.get("/api/desktop/me/").status_code in (401, 403)  # a session is not a device


def test_cross_workspace_device_endpoints_404(web, ws, bob):
    _, body = activate(web, ws)
    other = APIClient()
    other.force_authenticate(bob)
    assert other.get(f"/api/workspaces/{ws.id}/devices/").status_code == 404
    assert other.delete(f"/api/workspaces/{ws.id}/devices/{body['device_id']}/").status_code == 404
    bob_ws = Workspace.objects.for_user(bob).get()
    assert (
        other.delete(f"/api/workspaces/{bob_ws.id}/devices/{body['device_id']}/").status_code == 404
    )


def test_token_endpoint_is_throttled(web, ws, settings):
    settings.REST_FRAMEWORK = {
        **settings.REST_FRAMEWORK,
        "DEFAULT_THROTTLE_RATES": {
            **settings.REST_FRAMEWORK["DEFAULT_THROTTLE_RATES"],
            "desktop_token": "3/min",
        },
    }
    from rest_framework.throttling import ScopedRateThrottle

    ScopedRateThrottle.THROTTLE_RATES = settings.REST_FRAMEWORK["DEFAULT_THROTTLE_RATES"]
    codes = [exchange("x" * 20).status_code for _ in range(5)]
    assert codes[:3] == [400] * 3 and 429 in codes[3:]


# ---- device actions -----------------------------------------------------------------------


def test_allowlist_rejects_everything_else():
    assert validate({"action": "open_app", "target": "notepad"}) == {
        "action": "open_app",
        "target": "notepad",
    }
    for bad in [
        {"action": "open_app", "target": "cmd.exe"},
        {"action": "open_app", "target": "notepad; calc"},
        {"action": "shell", "target": "dir"},
        {"action": "media", "target": "delete_all"},
        {"action": "open_app", "target": "notepad", "extra": "x"},
        {"action": "open_app"},
        "notepad",
    ]:
        with pytest.raises(ValueError):
            validate(bad)


def chat(client, text):
    r = client.post("/api/desktop/chat/", {"content": text}, format="json")
    assert r.status_code == 201, r.content
    return r.json()


def test_device_action_requires_approval_on_the_pc(web, ws):
    client, _ = activate(web, ws)
    run = chat(client, "open notepad")
    assert run["status"] == "waiting_approval"
    approval = Approval.objects.get()
    assert approval.risk == "device" and approval.args == {
        "action": "open_app",
        "target": "notepad",
    }
    # The web app (and chats) can NOT approve a device action...
    r = web.post(f"/api/workspaces/{ws.id}/approvals/{approval.id}/approve/")
    assert r.status_code == 409 and r.json()["code"] == "device_approval_required"
    approval.refresh_from_db()
    assert approval.status == ApprovalStatus.PENDING
    # ...nothing runs before the PC approves and reports.
    listing = client.get("/api/desktop/approvals/").json()
    assert [a["id"] for a in listing] == [str(approval.id)]
    r = client.post(f"/api/desktop/approvals/{approval.id}/approve/")
    assert r.json()["status"] == "approved"
    r = client.post(f"/api/desktop/approvals/{approval.id}/result/", {"ok": True}, format="json")
    assert r.json()["status"] == "executed"
    # Final states are idempotent.
    r = client.post(f"/api/desktop/approvals/{approval.id}/result/", {"ok": False}, format="json")
    assert r.json()["status"] == "executed"
    assert AuditEvent.objects.filter(action="device.action_reported").exists()


def test_result_cannot_be_reported_without_approval(web, ws):
    client, _ = activate(web, ws)
    chat(client, "media mute")
    approval = Approval.objects.get()
    r = client.post(f"/api/desktop/approvals/{approval.id}/result/", {"ok": True}, format="json")
    assert r.json()["status"] == "pending"


def test_device_action_can_be_rejected_from_web_or_pc(web, ws):
    client, _ = activate(web, ws)
    chat(client, "open calculator")
    a = Approval.objects.get()
    assert (
        web.post(f"/api/workspaces/{ws.id}/approvals/{a.id}/reject/").json()["status"] == "rejected"
    )
    chat(client, "media next")
    b = Approval.objects.exclude(pk=a.pk).get()
    assert client.post(f"/api/desktop/approvals/{b.id}/reject/").json()["status"] == "rejected"


def test_disallowed_device_action_creates_no_approval(web, ws, monkeypatch):
    from agents import planner

    client, _ = activate(web, ws)
    monkeypatch.setattr(
        planner.MockPlanner,
        "DEVICE_RULES",
        [(__import__("re").compile(r"^run (.+)$"), "open_app")],
    )
    run = chat(client, "run cmd.exe")
    assert run["status"] == "completed" and Approval.objects.count() == 0


def test_device_cannot_touch_other_workspace_or_users_approvals(web, ws, bob):
    client, _ = activate(web, ws)
    chat(client, "open notepad")
    approval = Approval.objects.get()
    # A second device in another workspace sees nothing and gets 404.
    bob_web = APIClient()
    bob_web.force_authenticate(bob)
    bws = Workspace.objects.for_user(bob).get()
    code, _ = get_code(bob_web, bws)
    token = exchange(code).json()["token"]
    other = APIClient()
    other.credentials(HTTP_AUTHORIZATION=f"Bearer {token}")
    assert other.get("/api/desktop/approvals/").json() == []
    assert other.post(f"/api/desktop/approvals/{approval.id}/approve/").status_code == 404
    assert other.post(f"/api/desktop/approvals/{approval.id}/reject/").status_code == 404
    assert (
        other.post(
            f"/api/desktop/approvals/{approval.id}/result/", {"ok": True}, format="json"
        ).status_code
        == 404
    )


def test_desktop_chat_is_subject_to_plan_limits(web, ws):
    from tests.helpers import set_free_limits

    client, _ = activate(web, ws)
    set_free_limits(daily_messages=0)
    r = client.post("/api/desktop/chat/", {"content": "hi"}, format="json")
    assert r.status_code == 429 and r.json()["code"] == "limit_exceeded"


def test_desktop_cors_is_scoped(settings):
    c = APIClient()
    r = c.options("/api/desktop/me/", HTTP_ORIGIN="tauri://localhost")
    assert r.status_code == 204
    assert r["Access-Control-Allow-Origin"] == "tauri://localhost"
    assert "Access-Control-Allow-Credentials" not in r.headers
    # The desktop origin gets no CORS access to the cookie-based API.
    r = c.options("/api/workspaces/", HTTP_ORIGIN="tauri://localhost")
    assert "Access-Control-Allow-Origin" not in r.headers
    r = c.options("/api/desktop/me/", HTTP_ORIGIN="https://evil.example")
    assert "Access-Control-Allow-Origin" not in r.headers


def test_idle_device_token_expires_but_active_use_keeps_it_alive(web, ws):
    client, _ = activate(web, ws)
    assert client.get("/api/desktop/me/").status_code == 200
    Device.objects.update(last_seen_at=timezone.now() - timedelta(days=30))
    assert client.get("/api/desktop/me/").status_code == 200  # within the idle window
    Device.objects.update(last_seen_at=timezone.now() - timedelta(days=61))
    assert client.get("/api/desktop/me/").status_code == 401
