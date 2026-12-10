# Shared fixtures come from test_mail; pytest injects them by name.
# ruff: noqa: F811
import imaplib
import smtplib
import socket
from email.message import EmailMessage

import pytest
from rest_framework.test import APIClient

from ai_gateway.crypto import decrypt
from mail import imap, services
from mail.errors import MailProviderError
from mail.models import Mailbox, MailMessage
from usage.models import Plan
from workspaces.models import Membership, Role

from .test_mail import alice, client, ws  # noqa: F401

pytestmark = pytest.mark.django_db
APP_PASSWORD = "abcd efgh ijkl mnop"  # test-only value


def raw_mail(subject: str, body: str = "Please send the price list.", *, html=False) -> bytes:
    msg = EmailMessage()
    msg["From"] = "Karim <karim@shop.example>"
    msg["To"] = "alice@yahoo.com"
    msg["Subject"] = subject
    msg["Date"] = "Thu, 10 Dec 2026 08:00:00 +0600"
    msg["Message-ID"] = f"<{abs(hash(subject))}@shop.example>"
    if html:
        msg.set_content("<p>Hello <b>there</b></p>", subtype="html")
    else:
        msg.set_content(body)
    return msg.as_bytes()


@pytest.fixture
def server(monkeypatch):
    """Fake IMAP and SMTP servers. Records what was asked."""
    state: dict = {
        "uidvalidity": b"77",
        "mails": {1: (raw_mail("Price list"), "\\Seen"), 2: (raw_mail("Urgent order"), "")},
        "searches": [],
        "sent": [],
        "logins": [],
        "readonly": None,
    }

    class FakeImap:
        def login(self, user, password):
            state["logins"].append(("imap", user))
            if password != APP_PASSWORD:
                raise imaplib.IMAP4.error("AUTHENTICATIONFAILED")

        def select(self, box, readonly=False):
            state["readonly"] = readonly
            return "OK", [str(len(state["mails"])).encode()]

        def response(self, code):
            return code, [state["uidvalidity"]]

        def uid(self, command, *args):
            if command == "SEARCH":
                criteria = args[1]
                state["searches"].append(criteria)
                uids = sorted(state["mails"])
                if criteria.startswith("UID "):
                    low = int(criteria.split()[1].split(":")[0])
                    uids = [u for u in uids if u >= low] or [max(state["mails"])]
                return "OK", [" ".join(map(str, uids)).encode()]
            if command == "FETCH":
                uid = int(args[0])
                raw, flags = state["mails"][uid]
                meta = f"{uid} (UID {uid} FLAGS ({flags}) BODY[] {{{len(raw)}}}".encode()
                return "OK", [(meta, raw), b")"]
            raise AssertionError(command)

        def logout(self):
            return "BYE", []

    class FakeSmtp:
        def login(self, user, password):
            state["logins"].append(("smtp", user))
            if password != APP_PASSWORD:
                raise smtplib.SMTPAuthenticationError(535, b"bad")

        def send_message(self, msg):
            state["sent"].append(msg)

        def quit(self):
            pass

    monkeypatch.setattr(imap, "imap_client", lambda host, port: FakeImap())
    monkeypatch.setattr(imap, "smtp_client", lambda host, port: FakeSmtp())
    return state


def connect(client, ws, **extra):
    payload = {"email": "Alice@Yahoo.com", "password": APP_PASSWORD, **extra}
    return client.post(f"/api/workspaces/{ws.id}/mail/imap/", payload, format="json")


def test_connect_with_known_host_and_sync(client, ws, server) -> None:
    res = connect(client, ws)
    assert res.status_code == 201, res.content
    assert "password" not in str(res.json()) and APP_PASSWORD not in str(res.json())
    box = Mailbox.objects.get(provider="imap")
    assert box.email == "alice@yahoo.com"
    assert box.server_settings["imap_host"] == "imap.mail.yahoo.com"
    assert box.server_settings["username"] == "alice@yahoo.com"
    assert decrypt(box.refresh_token_encrypted) == APP_PASSWORD
    assert APP_PASSWORD not in str(box.server_settings)
    # The connect queued a sync (eager in tests), read-only so nothing is marked read.
    assert server["readonly"] is True
    msgs = {m.subject: m for m in MailMessage.objects.filter(mailbox=box)}
    assert set(msgs) == {"Price list", "Urgent order"}
    assert msgs["Urgent order"].is_unread and not msgs["Price list"].is_unread
    assert msgs["Price list"].from_email == "karim@shop.example"
    box.refresh_from_db()
    assert box.sync_cursor == "77:2"


def test_incremental_sync_only_fetches_new_uids(client, ws, server) -> None:
    connect(client, ws)
    box = Mailbox.objects.get()
    server["mails"][3] = (raw_mail("New invoice"), "")
    assert services.sync_mailbox(box) == 1
    assert server["searches"][-1] == "UID 3:*"
    # Nothing new: the server answers with the last UID, which is skipped.
    del server["mails"][3]
    server["mails"][3] = (raw_mail("New invoice"), "")
    assert services.sync_mailbox(box) == 0


def test_uidvalidity_change_starts_again(client, ws, server) -> None:
    connect(client, ws)
    box = Mailbox.objects.get()
    server["uidvalidity"] = b"88"
    services.sync_mailbox(box)
    assert server["searches"][-1].startswith("SINCE ")
    box.refresh_from_db()
    assert box.sync_cursor.startswith("88:")


def test_wrong_password_is_refused_and_nothing_saved(client, ws, server) -> None:
    res = connect(client, ws, password="wrong")
    assert res.status_code == 400 and res.json()["code"] == "imap_failed"
    assert not Mailbox.objects.exists()


def test_unknown_domain_needs_hosts(client, ws, server) -> None:
    res = client.post(
        f"/api/workspaces/{ws.id}/mail/imap/",
        {"email": "me@company.example", "password": APP_PASSWORD},
        format="json",
    )
    assert res.status_code == 400 and "server names" in res.json()["detail"]
    res = client.post(
        f"/api/workspaces/{ws.id}/mail/imap/",
        {
            "email": "me@company.example",
            "password": APP_PASSWORD,
            "imap_host": "mail.company.example",
            "smtp_host": "mail.company.example",
            "smtp_port": 587,
            "username": "me",
        },
        format="json",
    )
    assert res.status_code == 201, res.content
    assert Mailbox.objects.get().server_settings["smtp_port"] == 587


def test_only_tls_ports_are_accepted(client, ws, server) -> None:
    res = connect(client, ws, imap_port=143)
    assert res.status_code == 400
    res = connect(client, ws, smtp_port=25)
    assert res.status_code == 400


def test_private_hosts_are_refused(monkeypatch) -> None:
    def fake_dns(host, port, type=0):
        ip = {"mail.public.example": "93.184.216.34", "evil.example": "10.0.0.5"}[host]
        return [(socket.AF_INET, socket.SOCK_STREAM, 6, "", (ip, port))]

    monkeypatch.setattr(socket, "getaddrinfo", fake_dns)
    imap.check_host("mail.public.example", 993, imap.IMAP_PORTS)
    with pytest.raises(MailProviderError):
        imap.check_host("evil.example", 993, imap.IMAP_PORTS)
    with pytest.raises(MailProviderError):
        imap.check_host("mail.public.example", 25, imap.SMTP_PORTS)


def test_reply_goes_out_over_smtp(client, ws, server) -> None:
    connect(client, ws)
    msg = MailMessage.objects.get(subject="Urgent order")
    draft = client.post(f"/api/workspaces/{ws.id}/mail/messages/{msg.id}/draft/", {}, format="json")
    assert draft.status_code == 201, draft.content
    res = client.post(
        f"/api/workspaces/{ws.id}/mail/drafts/{draft.json()['id']}/send/",
        {"to": "karim@shop.example", "body": "Sent today."},
        format="json",
    )
    assert res.status_code == 200 and res.json()["status"] == "sent"
    sent = server["sent"][0]
    assert sent["From"] == "alice@yahoo.com" and sent["To"] == "karim@shop.example"
    assert sent["In-Reply-To"] == msg.rfc_message_id


def test_html_only_mail_is_read_as_text() -> None:
    fields = imap.message_fields(raw_mail("Hi", html=True), {"\\Flagged"})
    assert fields["body_text"] == "Hello there"
    assert "STARRED" in fields["labels"] and fields["is_unread"]


def test_guess_and_limits_and_privacy(client, ws, server, make_user) -> None:
    guess = client.get(f"/api/workspaces/{ws.id}/mail/imap/guess/", {"email": "x@zoho.com"})
    assert guess.json()["settings"]["imap_host"] == "imap.zoho.com"
    assert client.get(f"/api/workspaces/{ws.id}/mail/mailboxes/").json()["providers"]["imap"]
    connect(client, ws)
    Plan.objects.filter(is_default=True).update(max_mailboxes=1)
    res = connect(client, ws, email="second@yahoo.com")
    assert res.status_code == 403 and res.json()["code"] == "plan_limit"
    viewer = make_user(email="v@example.com", name="V")
    Membership.objects.create(workspace=ws, user=viewer, role=Role.VIEWER)
    other = APIClient()
    other.force_authenticate(viewer)
    assert connect(other, ws).status_code == 403
    assert other.get(f"/api/workspaces/{ws.id}/mail/messages/").json() == []
    stranger = make_user(email="eve@example.com", name="Eve")
    outsider = APIClient()
    outsider.force_authenticate(stranger)
    assert connect(outsider, ws).status_code == 404


def test_imap_can_be_turned_off(client, ws, server, settings) -> None:
    settings.MAIL_IMAP_ENABLED = False
    assert connect(client, ws).status_code == 400
    assert (
        client.get(f"/api/workspaces/{ws.id}/mail/mailboxes/").json()["providers"]["imap"] is False
    )
