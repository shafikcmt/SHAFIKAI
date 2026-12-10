import base64
import json
import time
from datetime import timedelta
from urllib.parse import parse_qs, urlparse

import httpx
import pytest
from django.utils import timezone
from rest_framework.test import APIClient

from ai_gateway.crypto import decrypt
from audit.models import AuditEvent
from mail import services
from mail.models import Mailbox, MailMessage
from mail.parse import html_to_text, message_fields
from usage.models import Plan
from workspaces.models import Membership, Role, Workspace

pytestmark = pytest.mark.django_db


def b64(text: str) -> str:
    return base64.urlsafe_b64encode(text.encode()).decode().rstrip("=")


def gmail_message(mid: str, subject: str = "Shipment date", days_ago: int = 1, html=False) -> dict:
    body = (
        {"mimeType": "text/html", "body": {"data": b64("<p>Hello <b>Rahim</b></p>")}}
        if html
        else {
            "mimeType": "text/plain",
            "body": {"data": b64("Please confirm the shipment date.")},
        }
    )
    return {
        "id": mid,
        "threadId": f"t-{mid}",
        "labelIds": ["INBOX", "UNREAD"],
        "snippet": "Please confirm &amp; reply",
        "internalDate": str(int((time.time() - days_ago * 86400) * 1000)),
        "payload": {
            "mimeType": "multipart/alternative",
            "headers": [
                {"name": "From", "value": "Buyer Ltd <buyer@example.com>"},
                {"name": "To", "value": "alice@example.com"},
                {"name": "Subject", "value": subject},
                {"name": "Message-ID", "value": f"<{mid}@mail.example.com>"},
            ],
            "parts": [body],
        },
    }


@pytest.fixture(autouse=True)
def google_setup(settings):
    settings.GOOGLE_OAUTH_CLIENT_ID = "test-client.apps.googleusercontent.com"
    settings.GOOGLE_OAUTH_CLIENT_SECRET = "test-client-secret"  # test-only value
    settings.GOOGLE_OAUTH_REDIRECT_URI = "https://app.example.test/api/mail/google/callback/"
    settings.WEB_ORIGIN = "https://app.example.test"


@pytest.fixture
def google(monkeypatch):
    """Fake Google: token endpoint, profile, messages, history. Records requests."""
    state: dict = {
        "requests": [],
        "messages": {"m1": gmail_message("m1"), "m2": gmail_message("m2", "Invoice", html=True)},
        "history": None,
        "token_error": None,
        "sent": [],
        "send_status": 200,
        "granted": "https://www.googleapis.com/auth/gmail.readonly https://www.googleapis.com/auth/gmail.send",
    }

    def handler(request: httpx.Request) -> httpx.Response:
        state["requests"].append(request)
        url = request.url
        if url.host == "oauth2.googleapis.com" and url.path == "/token":
            if state["token_error"]:
                return httpx.Response(400, json={"error": state["token_error"]})
            return httpx.Response(
                200,
                json={
                    "access_token": "ya29.access",
                    "refresh_token": "1//refresh",
                    "expires_in": 3599,
                    "scope": state["granted"],
                },
            )
        if url.path == "/revoke":
            return httpx.Response(200)
        path = url.path.removeprefix("/gmail/v1/users/me")
        if path == "/profile":
            return httpx.Response(200, json={"emailAddress": "Alice@Gmail.com", "historyId": "500"})
        if path == "/messages":
            return httpx.Response(200, json={"messages": [{"id": k} for k in state["messages"]]})
        if path == "/messages/send" and request.method == "POST":
            state["sent"].append(json.loads(request.content))
            if state["send_status"] != 200:
                return httpx.Response(state["send_status"], json={})
            return httpx.Response(200, json={"id": f"sent{len(state['sent'])}"})
        if path.startswith("/messages/"):
            mid = path.rsplit("/", 1)[1]
            msg = state["messages"].get(mid)
            return httpx.Response(200, json=msg) if msg else httpx.Response(404, json={})
        if path == "/history":
            if state["history"] == "expired":
                return httpx.Response(404, json={})
            return httpx.Response(200, json=state["history"] or {"historyId": "600"})
        return httpx.Response(404, json={})

    monkeypatch.setattr(
        "mail.google.http_client", lambda: httpx.Client(transport=httpx.MockTransport(handler))
    )
    return state


@pytest.fixture
def alice(make_user):
    return make_user(email="alice@example.com", name="Alice")


@pytest.fixture
def ws(alice) -> Workspace:
    return Workspace.objects.get(memberships__user=alice)


@pytest.fixture
def client(api: APIClient, alice) -> APIClient:
    api.force_authenticate(alice)
    return api


def connect(client, ws, google) -> Mailbox:
    res = client.post(f"/api/workspaces/{ws.id}/mail/connect/")
    assert res.status_code == 200, res.content
    query = parse_qs(urlparse(res.json()["url"]).query)
    assert query["code_challenge_method"] == ["S256"]
    assert query["access_type"] == ["offline"]
    back = client.get("/api/mail/google/callback/", {"state": query["state"][0], "code": "4/abc"})
    assert back.status_code == 302
    assert back["Location"] == "https://app.example.test/app/mail?mail=connected"
    return Mailbox.objects.get()


# --- parsing ---------------------------------------------------------------------------------


def test_parse_plain_and_html() -> None:
    fields = message_fields(gmail_message("x"))
    assert fields["from_email"] == "buyer@example.com" and fields["from_name"] == "Buyer Ltd"
    assert fields["body_text"] == "Please confirm the shipment date."
    assert fields["snippet"] == "Please confirm & reply"
    assert fields["is_unread"] is True
    assert message_fields(gmail_message("y", html=True))["body_text"] == "Hello Rahim"
    assert html_to_text("<style>x{}</style><p>a</p><script>bad()</script><p>b</p>") == "a\nb"


# --- connect ---------------------------------------------------------------------------------


def test_connect_stores_encrypted_tokens_and_syncs(client, ws, google, alice) -> None:
    box = connect(client, ws, google)
    assert box.email == "alice@gmail.com" and box.user == alice
    assert "1//refresh" not in box.refresh_token_encrypted
    assert decrypt(box.refresh_token_encrypted) == "1//refresh"
    # The callback queued a sync (eager in tests): both inbox messages are stored.
    assert MailMessage.objects.filter(mailbox=box).count() == 2
    box.refresh_from_db()
    assert box.history_id == "500" and box.last_synced_at is not None
    token_req = next(r for r in google["requests"] if r.url.path == "/token")
    assert b"code_verifier=" in token_req.content
    assert AuditEvent.objects.filter(action="mail.mailbox.connected").exists()


def test_callback_rejects_wrong_state(client, ws, google) -> None:
    client.post(f"/api/workspaces/{ws.id}/mail/connect/")
    back = client.get("/api/mail/google/callback/", {"state": "forged", "code": "4/abc"})
    assert "mail=error" in back["Location"]
    assert not Mailbox.objects.exists()


def test_callback_from_another_session_fails(client, ws, google, alice) -> None:
    res = client.post(f"/api/workspaces/{ws.id}/mail/connect/")
    state = parse_qs(urlparse(res.json()["url"]).query)["state"][0]
    other = APIClient()
    other.force_authenticate(alice)  # same user, different browser session
    back = other.get("/api/mail/google/callback/", {"state": state, "code": "4/abc"})
    assert "mail=error" in back["Location"]
    assert not Mailbox.objects.exists()


def test_missing_send_scope_is_refused(client, ws, google) -> None:
    google["granted"] = "https://www.googleapis.com/auth/gmail.readonly"
    res = client.post(f"/api/workspaces/{ws.id}/mail/connect/")
    state = parse_qs(urlparse(res.json()["url"]).query)["state"][0]
    back = client.get("/api/mail/google/callback/", {"state": state, "code": "4/abc"})
    assert "mail=error" in back["Location"] and "sending" in back["Location"]
    assert not Mailbox.objects.exists()


def test_user_denied_consent(client, ws, google) -> None:
    client.post(f"/api/workspaces/{ws.id}/mail/connect/")
    back = client.get("/api/mail/google/callback/", {"error": "access_denied"})
    assert back["Location"].endswith("mail=denied")


def test_not_configured(client, ws, settings) -> None:
    settings.GOOGLE_OAUTH_CLIENT_ID = None
    res = client.post(f"/api/workspaces/{ws.id}/mail/connect/")
    assert res.status_code == 409 and res.json()["code"] == "mail_unavailable"
    assert client.get(f"/api/workspaces/{ws.id}/mail/mailboxes/").json()["configured"] is False


def test_mailbox_limit_per_plan(client, ws, google) -> None:
    connect(client, ws, google)
    Plan.objects.filter(is_default=True).update(max_mailboxes=1)
    res = client.post(f"/api/workspaces/{ws.id}/mail/connect/")
    assert res.status_code == 403 and res.json()["code"] == "plan_limit"


def test_viewer_cannot_connect(api, ws, make_user) -> None:
    viewer = make_user(email="v@example.com", name="V")
    Membership.objects.create(workspace=ws, user=viewer, role=Role.VIEWER)
    api.force_authenticate(viewer)
    assert api.post(f"/api/workspaces/{ws.id}/mail/connect/").status_code == 403


# --- sync ------------------------------------------------------------------------------------


def test_incremental_sync_adds_only_new_messages(client, ws, google) -> None:
    box = connect(client, ws, google)
    google["messages"]["m3"] = gmail_message("m3", "New order")
    google["history"] = {
        "historyId": "700",
        "history": [{"messagesAdded": [{"message": {"id": "m3"}}, {"message": {"id": "m1"}}]}],
    }
    assert services.sync_mailbox(box) == 1
    box.refresh_from_db()
    assert box.history_id == "700"
    assert MailMessage.objects.filter(mailbox=box).count() == 3


def test_expired_history_falls_back_to_full_sync(client, ws, google) -> None:
    box = connect(client, ws, google)
    MailMessage.objects.all().delete()
    google["history"] = "expired"
    assert services.sync_mailbox(box) == 2


def test_revoked_access_marks_needs_reconnect(client, ws, google) -> None:
    box = connect(client, ws, google)
    box.access_token_expires_at = timezone.now() - timedelta(minutes=1)
    box.save()
    google["token_error"] = "invalid_grant"
    assert services.sync_mailbox(box) == 0
    box.refresh_from_db()
    assert box.status == Mailbox.Status.NEEDS_RECONNECT


def test_old_mail_is_pruned(client, ws, google, settings) -> None:
    google["messages"] = {"old": gmail_message("old", days_ago=40), "new": gmail_message("new")}
    box = connect(client, ws, google)
    assert list(MailMessage.objects.filter(mailbox=box).values_list("provider_id", flat=True)) == [
        "new"
    ]


# --- privacy ---------------------------------------------------------------------------------


def test_disconnect_deletes_mail_and_revokes(client, ws, google) -> None:
    box = connect(client, ws, google)
    res = client.delete(f"/api/workspaces/{ws.id}/mail/mailboxes/{box.id}/")
    assert res.status_code == 204
    assert not Mailbox.objects.exists() and not MailMessage.objects.exists()
    assert any(r.url.path == "/revoke" for r in google["requests"])


def test_mail_is_private_to_its_owner(client, ws, google, make_user) -> None:
    box = connect(client, ws, google)
    msg = MailMessage.objects.filter(mailbox=box).first()
    teammate = make_user(email="bob@example.com", name="Bob")
    Membership.objects.create(workspace=ws, user=teammate, role=Role.ADMIN)
    other = APIClient()
    other.force_authenticate(teammate)
    base = f"/api/workspaces/{ws.id}/mail"
    assert other.get(f"{base}/mailboxes/").json()["mailboxes"] == []
    assert other.get(f"{base}/messages/").json() == []
    assert other.get(f"{base}/messages/{msg.id}/").status_code == 404
    assert other.delete(f"{base}/mailboxes/{box.id}/").status_code == 404
    assert other.post(f"{base}/mailboxes/{box.id}/sync/").status_code == 404
    # Another workspace's member cannot reach it either.
    stranger = make_user(email="eve@example.com", name="Eve")
    outsider = APIClient()
    outsider.force_authenticate(stranger)
    assert outsider.get(f"{base}/messages/").status_code == 404


def test_message_list_and_detail(client, ws, google) -> None:
    connect(client, ws, google)
    listed = client.get(f"/api/workspaces/{ws.id}/mail/messages/", {"q": "invoice"}).json()
    assert [m["subject"] for m in listed] == ["Invoice"]
    assert "body_text" not in listed[0]
    detail = client.get(f"/api/workspaces/{ws.id}/mail/messages/{listed[0]['id']}/").json()
    assert detail["body_text"] == "Hello Rahim"
