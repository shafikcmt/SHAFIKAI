# Shared fixtures come from test_mail; pytest injects them by name.
# ruff: noqa: F811
import base64
from datetime import timedelta
from email import message_from_bytes
from urllib.parse import parse_qs, urlparse

import httpx
import pytest
from django.utils import timezone
from rest_framework.test import APIClient

from ai_gateway.crypto import decrypt
from mail import microsoft, services
from mail.models import Mailbox, MailMessage
from workspaces.models import Membership, Role

from .test_mail import alice, client, ws  # noqa: F401

pytestmark = pytest.mark.django_db

LONG_ID = "AAMkAGI2TG93AAA=" + "x" * 120  # Graph ids are longer than Gmail's


def graph_message(
    mid: str, subject: str = "PO 88 delivery", *, hours_ago: int = 2, **extra
) -> dict:
    received = (timezone.now() - timedelta(hours=hours_ago)).strftime("%Y-%m-%dT%H:%M:%SZ")
    return {
        "id": mid,
        "conversationId": f"conv-{mid[:10]}",
        "internetMessageId": f"<{mid[:10]}@outlook.example.com>",
        "from": {"emailAddress": {"name": "Supplier Co", "address": "sales@supplier.example"}},
        "toRecipients": [{"emailAddress": {"name": "Alice", "address": "alice@contoso.example"}}],
        "ccRecipients": [],
        "subject": subject,
        "bodyPreview": "Delivery is planned for Monday.",
        "body": {"contentType": "text", "content": "Delivery is planned for Monday."},
        "receivedDateTime": received,
        "isRead": False,
        "importance": "normal",
        "flag": {"flagStatus": "notFlagged"},
        **extra,
    }


@pytest.fixture(autouse=True)
def microsoft_setup(settings):
    settings.MICROSOFT_OAUTH_CLIENT_ID = "11111111-2222-3333-4444-555555555555"
    settings.MICROSOFT_OAUTH_CLIENT_SECRET = "test-ms-secret"  # test-only value
    settings.MICROSOFT_OAUTH_TENANT = "common"
    settings.MICROSOFT_OAUTH_REDIRECT_URI = "https://app.example.test/api/mail/microsoft/callback/"
    settings.WEB_ORIGIN = "https://app.example.test"


@pytest.fixture
def graph(monkeypatch):
    """Fake Microsoft identity platform + Graph. Records requests."""
    state: dict = {
        "requests": [],
        "messages": {LONG_ID: graph_message(LONG_ID), "m2": graph_message("m2", "Invoice 12")},
        "delta_expired": False,
        "token_error": None,
        "refresh_counter": 0,
        "sent": [],
        "scope": "offline_access User.Read Mail.Read Mail.Send",
    }

    def handler(request: httpx.Request) -> httpx.Response:
        state["requests"].append(request)
        url = request.url
        if url.host == "login.microsoftonline.com" and url.path.endswith("/token"):
            if state["token_error"]:
                return httpx.Response(400, json={"error": state["token_error"]})
            state["refresh_counter"] += 1
            return httpx.Response(
                200,
                json={
                    "access_token": f"eyJ.access.{state['refresh_counter']}",
                    "refresh_token": f"M.refresh.{state['refresh_counter']}",
                    "expires_in": 3599,
                    "scope": state["scope"],
                },
            )
        path = url.path.removeprefix("/v1.0")
        if path == "/me":
            return httpx.Response(200, json={"mail": "Alice@Contoso.example"})
        if path == "/me/mailFolders/inbox/messages/delta":
            if "token=old" in str(url) and state["delta_expired"]:
                return httpx.Response(410, json={})
            if "token=page2" in str(url):
                return httpx.Response(
                    200,
                    json={
                        "value": [{"id": "m2"}, {"id": "gone", "@removed": {"reason": "deleted"}}],
                        "@odata.deltaLink": "https://graph.microsoft.com/v1.0/me/mailFolders/inbox/messages/delta?$deltatoken=old",
                    },
                )
            return httpx.Response(
                200,
                json={
                    "value": [{"id": LONG_ID}],
                    "@odata.nextLink": "https://graph.microsoft.com/v1.0/me/mailFolders/inbox/messages/delta?$skiptoken=page2",
                },
            )
        if path == "/me/sendMail":
            state["sent"].append(request.content)
            return httpx.Response(202)
        if path.startswith("/me/messages/"):
            msg = state["messages"].get(path.removeprefix("/me/messages/"))
            return httpx.Response(200, json=msg) if msg else httpx.Response(404, json={})
        return httpx.Response(404, json={})

    monkeypatch.setattr(
        "mail.microsoft.http_client",
        lambda: httpx.Client(transport=httpx.MockTransport(handler)),
    )
    return state


def connect_outlook(client, ws) -> Mailbox:
    res = client.post(
        f"/api/workspaces/{ws.id}/mail/connect/", {"provider": "outlook"}, format="json"
    )
    assert res.status_code == 200, res.content
    url = urlparse(res.json()["url"])
    assert url.netloc == "login.microsoftonline.com" and url.path == "/common/oauth2/v2.0/authorize"
    query = parse_qs(url.query)
    assert query["code_challenge_method"] == ["S256"]
    assert "offline_access" in query["scope"][0] and "Mail.Send" in query["scope"][0]
    back = client.get(
        "/api/mail/microsoft/callback/", {"state": query["state"][0], "code": "0.abc"}
    )
    assert back.status_code == 302
    assert back["Location"] == "https://app.example.test/app/mail?mail=connected", back["Location"]
    return Mailbox.objects.get(provider="outlook")


def test_connect_outlook_and_sync_with_delta(client, ws, graph) -> None:
    box = connect_outlook(client, ws)
    assert box.email == "alice@contoso.example"
    assert decrypt(box.refresh_token_encrypted) == "M.refresh.1"
    token_req = next(r for r in graph["requests"] if r.url.path.endswith("/token"))
    assert b"code_verifier=" in token_req.content
    # The callback queued a sync (eager in tests): two delta pages, removed items skipped.
    assert set(MailMessage.objects.filter(mailbox=box).values_list("provider_id", flat=True)) == {
        LONG_ID,
        "m2",
    }
    box.refresh_from_db()
    assert box.sync_cursor.endswith("$deltatoken=old")
    msg = MailMessage.objects.get(provider_id="m2")
    assert msg.from_email == "sales@supplier.example" and msg.is_unread
    assert msg.body_text == "Delivery is planned for Monday."


def test_expired_delta_link_starts_again(client, ws, graph) -> None:
    box = connect_outlook(client, ws)
    MailMessage.objects.all().delete()
    graph["delta_expired"] = True
    assert services.sync_mailbox(box) == 2
    box.refresh_from_db()
    assert box.last_error == ""


def test_refresh_token_is_rotated(client, ws, graph) -> None:
    box = connect_outlook(client, ws)
    box.access_token_expires_at = timezone.now() - timedelta(minutes=1)
    box.save()
    microsoft.access_token(box)
    box.refresh_from_db()
    assert decrypt(box.refresh_token_encrypted) == "M.refresh.2"


def test_revoked_outlook_needs_reconnect(client, ws, graph) -> None:
    box = connect_outlook(client, ws)
    box.access_token_expires_at = timezone.now() - timedelta(minutes=1)
    box.save()
    graph["token_error"] = "invalid_grant"
    assert services.sync_mailbox(box) == 0
    box.refresh_from_db()
    assert box.status == Mailbox.Status.NEEDS_RECONNECT


def test_missing_send_permission_is_refused(client, ws, graph) -> None:
    graph["scope"] = "offline_access User.Read Mail.Read"
    res = client.post(
        f"/api/workspaces/{ws.id}/mail/connect/", {"provider": "outlook"}, format="json"
    )
    state = parse_qs(urlparse(res.json()["url"]).query)["state"][0]
    back = client.get("/api/mail/microsoft/callback/", {"state": state, "code": "0.abc"})
    assert "mail=error" in back["Location"] and not Mailbox.objects.exists()


def test_state_from_gmail_flow_cannot_finish_outlook(client, ws, graph, settings) -> None:
    settings.GOOGLE_OAUTH_CLIENT_ID = "g-client"
    settings.GOOGLE_OAUTH_CLIENT_SECRET = "g-secret"  # test-only value
    res = client.post(
        f"/api/workspaces/{ws.id}/mail/connect/", {"provider": "gmail"}, format="json"
    )
    state = parse_qs(urlparse(res.json()["url"]).query)["state"][0]
    back = client.get("/api/mail/microsoft/callback/", {"state": state, "code": "0.abc"})
    assert "mail=error" in back["Location"] and not Mailbox.objects.exists()


def test_flags_map_to_importance(graph) -> None:
    fields = microsoft.message_fields(
        graph_message("x", "Hello", importance="high", isRead=True, flag={"flagStatus": "flagged"})
    )
    assert fields["labels"] == ["INBOX", "IMPORTANT", "STARRED"] and not fields["is_unread"]
    html = graph_message("y", body={"contentType": "html", "content": "<p>Hi <b>there</b></p>"})
    assert microsoft.message_fields(html)["body_text"] == "Hi there"


def test_reply_sent_through_graph_with_reply_headers(client, ws, graph) -> None:
    connect_outlook(client, ws)
    msg = MailMessage.objects.get(provider_id="m2")
    draft = client.post(f"/api/workspaces/{ws.id}/mail/messages/{msg.id}/draft/", {}, format="json")
    assert draft.status_code == 201, draft.content
    res = client.post(
        f"/api/workspaces/{ws.id}/mail/drafts/{draft.json()['id']}/send/",
        {"to": "sales@supplier.example", "body": "Monday works."},
        format="json",
    )
    assert res.status_code == 200 and res.json()["status"] == "sent"
    mime = message_from_bytes(base64.b64decode(graph["sent"][0]))
    assert mime["From"] == "alice@contoso.example"
    assert mime["In-Reply-To"] == "<m2@outlook.example.com>"
    send_req = next(r for r in graph["requests"] if r.url.path.endswith("/sendMail"))
    assert send_req.headers["Content-Type"] == "text/plain"


def test_graph_links_never_get_the_token_elsewhere(client, ws, graph) -> None:
    box = connect_outlook(client, ws)
    with pytest.raises(services.MailProviderError):
        microsoft.api_get(box, "https://evil.example/v1.0/me")
    assert not any(r.url.host == "evil.example" for r in graph["requests"])


def test_providers_listed_and_outlook_mail_private(client, ws, graph, make_user) -> None:
    box = connect_outlook(client, ws)
    body = client.get(f"/api/workspaces/{ws.id}/mail/mailboxes/").json()
    assert body["providers"]["outlook"] is True
    teammate = make_user(email="bob@example.com", name="Bob")
    Membership.objects.create(workspace=ws, user=teammate, role=Role.ADMIN)
    other = APIClient()
    other.force_authenticate(teammate)
    assert other.get(f"/api/workspaces/{ws.id}/mail/messages/").json() == []
    assert other.delete(f"/api/workspaces/{ws.id}/mail/mailboxes/{box.id}/").status_code == 404


def test_unknown_provider_is_refused(client, ws) -> None:
    res = client.post(f"/api/workspaces/{ws.id}/mail/connect/", {"provider": "aol"}, format="json")
    assert res.status_code == 409


def test_disconnect_outlook_deletes_mail(client, ws, graph) -> None:
    box = connect_outlook(client, ws)
    assert client.delete(f"/api/workspaces/{ws.id}/mail/mailboxes/{box.id}/").status_code == 204
    assert not MailMessage.objects.exists()
