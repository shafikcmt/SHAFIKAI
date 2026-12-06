import itertools
import subprocess
import sys
from datetime import timedelta

import pytest
from django.core import mail
from django.core.cache import cache
from django.test import override_settings
from django.utils import timezone
from rest_framework.test import APIClient

from agents.models import AgentRun, Approval, Persona
from channels import linking, telegram
from channels.models import EmailLog, LinkCode, TelegramLink, TelegramUpdate
from channels.tasks import send_receipt_email, send_welcome_email
from conversations.models import Conversation
from tasks.models import Reminder
from tasks.tasks import send_daily_digests
from tests.helpers import set_free_limits
from usage.models import UsageEvent
from workspaces.models import Membership, Workspace

pytestmark = pytest.mark.django_db
SECRET = "test-telegram-secret"
_ids = itertools.count(1000)


@pytest.fixture(autouse=True)
def _clean_outbox():
    telegram.OUTBOX.clear()
    yield
    telegram.OUTBOX.clear()


@pytest.fixture
def ws(alice, api):
    api.force_authenticate(alice)
    return Workspace.objects.for_user(alice).get()


def update(text, tg_user=111, chat_type="private", update_id=None, is_bot=False, **extra):
    return {
        "update_id": update_id or next(_ids),
        "message": {
            "message_id": 1,
            "text": text,
            "chat": {"id": tg_user, "type": chat_type},
            "from": {"id": tg_user, "is_bot": is_bot, "username": f"user{tg_user}"},
            **extra,
        },
    }


def hook(payload, secret=SECRET, client=None):
    client = client or APIClient(enforce_csrf_checks=True)  # no session/CSRF: secret header only
    headers = {"HTTP_X_TELEGRAM_BOT_API_SECRET_TOKEN": secret} if secret is not None else {}
    return client.post("/api/channels/telegram/webhook/", payload, format="json", **headers)


def link_account(api, ws, tg_user=111):
    code = api.post(f"/api/workspaces/{ws.id}/telegram/link-code/").json()["code"]
    assert hook(update(f"/link {code}", tg_user)).status_code == 200
    telegram.OUTBOX.clear()
    return code


def last_reply():
    return telegram.OUTBOX[-1]["text"]


# ---------- webhook authentication ----------
def test_webhook_rejects_missing_or_wrong_secret():
    assert hook(update("hi"), secret=None).status_code == 403
    assert hook(update("hi"), secret="nope").status_code == 403
    assert TelegramUpdate.objects.count() == 0 and telegram.OUTBOX == []


def test_webhook_fails_closed_when_disabled_or_secret_unset():
    with override_settings(TELEGRAM_MODE="disabled"):
        assert hook(update("hi")).status_code == 404
    with override_settings(TELEGRAM_WEBHOOK_SECRET=""):
        assert hook(update("hi"), secret="").status_code == 404


def test_webhook_rejects_malformed_update():
    assert hook({"message": {}}).status_code == 400
    assert hook({"update_id": "x"}).status_code == 400


def test_update_is_processed_once(api, ws):
    link_account(api, ws)
    u = update("hello agent", update_id=777)
    assert hook(u).json() == {"ok": True}
    assert hook(u).json() == {"ok": True, "duplicate": True}
    assert AgentRun.objects.count() == 1 and len(telegram.OUTBOX) == 1
    assert TelegramUpdate.objects.get(pk=777).status == "done"


def test_handler_crash_is_recorded_and_not_retried(monkeypatch):
    monkeypatch.setattr("channels.views.handle_update", lambda u: 1 / 0)
    assert hook(update("x", update_id=888)).status_code == 200
    assert TelegramUpdate.objects.get(pk=888).status == "failed"


# ---------- linking ----------
def test_link_code_flow_and_single_use(api, ws, bob):
    r = api.post(f"/api/workspaces/{ws.id}/telegram/link-code/")
    assert r.status_code == 201
    code = r.json()["code"]
    assert len(code) == 8 and r.json()["deep_link"] == f"https://t.me/test_bot?start={code}"
    assert code not in LinkCode.objects.get().code_hash  # only a keyed hash is stored

    hook(update(f"/start {code}", tg_user=111))
    assert "Linked to workspace" in last_reply()
    link = TelegramLink.objects.get()
    assert (link.workspace_id, link.telegram_user_id, link.username) == (ws.id, 111, "user111")
    assert LinkCode.objects.get().used_at is not None

    hook(update(f"/link {code}", tg_user=222))  # reuse by someone else
    assert "invalid or has expired" in last_reply() and TelegramLink.objects.count() == 1


def test_expired_and_wrong_codes_rejected(api, ws):
    code, _ = linking.create_code(ws, ws.memberships.get().user)
    LinkCode.objects.update(expires_at=timezone.now() - timedelta(seconds=1))
    hook(update(f"/link {code}"))
    assert "invalid or has expired" in last_reply()
    hook(update("/link ZZZZZZZZ", tg_user=333))
    assert "invalid or has expired" in last_reply() and TelegramLink.objects.count() == 0


def test_link_attempts_are_rate_limited():
    cache.clear()
    for _ in range(5):
        hook(update("/link AAAAAAAA", tg_user=444))
    hook(update("/link AAAAAAAA", tg_user=444))
    assert "Too many attempts" in last_reply()


def test_already_linked_telegram_account_cannot_link_again(api, ws):
    link_account(api, ws)
    code = api.post(f"/api/workspaces/{ws.id}/telegram/link-code/").json()["code"]
    hook(update(f"/link {code}"))
    assert "already linked" in last_reply() and TelegramLink.objects.count() == 1


def test_unlink_command_and_endpoint(api, ws):
    link_account(api, ws)
    hook(update("/unlink"))
    assert "Unlinked" in last_reply() and TelegramLink.objects.count() == 0
    link_account(api, ws, tg_user=555)
    link = TelegramLink.objects.get()
    assert api.get(f"/api/workspaces/{ws.id}/telegram/").json()["links"][0]["username"] == "user555"
    assert api.delete(f"/api/workspaces/{ws.id}/telegram/{link.id}/").status_code == 204
    assert TelegramLink.objects.count() == 0


# ---------- chatting: same agent, same limits, same approval gate ----------
def test_linked_user_chats_with_agent_and_usage_is_recorded(api, ws):
    link_account(api, ws)
    Persona.objects.update_or_create(workspace=ws, defaults={"name": "Nora"})
    hook(update("hello from telegram"))
    assert last_reply().startswith("[Nora|en]") and "hello from telegram" in last_reply()
    conv = Conversation.objects.get(title="Telegram")
    assert conv.messages.count() == 2
    ev = UsageEvent.objects.get()
    assert (ev.provider, ev.model, ev.key_source, ev.workspace_id) == (
        "mock",
        "mock-1",
        "platform",
        ws.id,
    )
    hook(update("second message"))
    assert Conversation.objects.filter(title="Telegram").count() == 1  # one thread per link


def test_telegram_obeys_plan_limits_before_any_work(api, ws):
    link_account(api, ws)
    set_free_limits(daily_messages=1)
    hook(update("first"))
    hook(update("second"))
    assert "Daily message limit" in last_reply()
    assert AgentRun.objects.count() == 1 and UsageEvent.objects.count() == 1


def test_write_tools_still_need_approval_in_the_app(api, ws):
    link_account(api, ws)
    hook(update("remind me to call mom"))
    assert "approve or reject" in last_reply() and "web app" in last_reply()
    assert Reminder.objects.count() == 0 and Approval.objects.get().status == "pending"
    hook(update("/approve 1"))  # there is no approve-from-chat path
    assert Reminder.objects.count() == 0


def test_unlinked_user_gets_instructions_and_no_agent_run():
    hook(update("hello?", tg_user=999))
    assert "not linked yet" in last_reply() and AgentRun.objects.count() == 0


def test_groups_bots_and_non_text_are_ignored(api, ws):
    link_account(api, ws)
    hook(update("hi", chat_type="group"))
    hook(update("hi", is_bot=True))
    hook(
        {
            "update_id": next(_ids),
            "message": {"chat": {"id": 1, "type": "private"}, "from": {"id": 111}, "photo": []},
        }
    )
    hook({"update_id": next(_ids), "edited_message": {"text": "x"}})
    assert telegram.OUTBOX == [] and AgentRun.objects.count() == 0


def test_viewer_role_cannot_chat_from_telegram(api, ws, bob):
    link = TelegramLink.objects.create(workspace=ws, user=bob, telegram_user_id=321, chat_id=321)
    Membership.objects.create(workspace=ws, user=bob, role="viewer")
    hook(update("hello", tg_user=link.telegram_user_id))
    assert "read-only" in last_reply() and AgentRun.objects.count() == 0


def test_status_and_help_commands(api, ws):
    link_account(api, ws)
    hook(update("/status"))
    assert "Plan: free" in last_reply() and "/30 messages" in last_reply()
    hook(update("/help"))
    assert "/unlink" in last_reply()


# ---------- tenancy / roles for the web endpoints ----------
def test_cross_workspace_telegram_endpoints_404(api, alice, bob):
    bob_ws = Workspace.objects.for_user(bob).get()
    bob_link = TelegramLink.objects.create(
        workspace=bob_ws, user=bob, telegram_user_id=7, chat_id=7
    )
    api.force_authenticate(alice)
    base = f"/api/workspaces/{bob_ws.id}/telegram/"
    assert api.get(base).status_code == 404
    assert api.post(base + "link-code/").status_code == 404
    assert api.delete(f"{base}{bob_link.id}/").status_code == 404
    own = Workspace.objects.for_user(alice).get()
    assert api.delete(f"/api/workspaces/{own.id}/telegram/{bob_link.id}/").status_code == 404
    assert TelegramLink.objects.filter(pk=bob_link.pk).exists() and LinkCode.objects.count() == 0


def test_only_admins_create_codes_and_unlink(api, ws, bob):
    Membership.objects.create(workspace=ws, user=bob, role="member")
    api.force_authenticate(bob)
    assert api.get(f"/api/workspaces/{ws.id}/telegram/").status_code == 200
    assert api.post(f"/api/workspaces/{ws.id}/telegram/link-code/").status_code == 403


def test_link_code_503_when_telegram_disabled(api, ws):
    with override_settings(TELEGRAM_MODE="disabled"):
        assert api.post(f"/api/workspaces/{ws.id}/telegram/link-code/").status_code == 503


# ---------- Telegram client ----------
def test_live_send_chunks_long_messages(monkeypatch):
    calls = []

    class R:
        def raise_for_status(self):
            pass

    monkeypatch.setattr(telegram.requests, "post", lambda url, **kw: calls.append((url, kw)) or R())
    with override_settings(TELEGRAM_MODE="live", TELEGRAM_BOT_TOKEN="123:abc"):
        telegram.send_message(5, "x" * 5000)
    assert len(calls) == 2 and calls[0][0].endswith("/bot123:abc/sendMessage")
    assert [len(c[1]["json"]["text"]) for c in calls] == [4096, 904]


def test_set_webhook_command_sends_secret(monkeypatch):
    from django.core.management import call_command
    from django.core.management.base import CommandError

    seen = {}

    class R:
        def raise_for_status(self):
            pass

        def json(self):
            return {"ok": True}

    monkeypatch.setattr(
        telegram.requests, "post", lambda url, **kw: seen.update(url=url, **kw) or R()
    )
    with override_settings(TELEGRAM_MODE="live", TELEGRAM_BOT_TOKEN="123:abc"):
        call_command("telegram_set_webhook", "https://example.com/api/channels/telegram/webhook/")
        assert seen["json"]["secret_token"] == SECRET and seen["json"]["allowed_updates"] == [
            "message"
        ]
        with pytest.raises(CommandError):
            call_command("telegram_set_webhook", "http://insecure.example.com/")
    with pytest.raises(CommandError):  # mock mode
        call_command("telegram_set_webhook", "https://example.com/x")


def test_prod_settings_refuse_mock_telegram_and_console_email():
    base = {
        "DJANGO_SECRET_KEY": "x" * 50,
        "DATABASE_URL": "postgres://u:p@h/d",
        "FIELD_ENCRYPTION_KEY": "k",
        "DJANGO_ALLOWED_HOSTS": "example.com",
        "PATH": "",
    }
    code = "import config.settings.prod"
    for extra, needle in (
        (
            {
                "TELEGRAM_MODE": "mock",
                "EMAIL_BACKEND": "django.core.mail.backends.smtp.EmailBackend",
            },
            "mock",
        ),
        ({"EMAIL_BACKEND": "django.core.mail.backends.console.EmailBackend"}, "EMAIL_BACKEND"),
    ):
        r = subprocess.run(
            [sys.executable, "-c", code], capture_output=True, text=True, env={**base, **extra}
        )
        assert r.returncode != 0 and needle in r.stderr


# ---------- email ----------
def test_signup_sends_welcome_email_once(api, django_capture_on_commit_callbacks):
    api.logout()
    with django_capture_on_commit_callbacks(execute=True):
        api.post(
            "/api/auth/signup/",
            {"email": "new@example.com", "password": "Str0ng-pass-phrase-9", "first_name": "Nia"},
        )
    msgs = [m for m in mail.outbox if "Welcome" in m.subject]
    assert len(msgs) == 1 and msgs[0].to == ["new@example.com"] and "Hi Nia" in msgs[0].body
    assert "Str0ng-pass" not in msgs[0].body
    from accounts.models import User

    uid = User.objects.get(email="new@example.com").pk
    assert send_welcome_email(str(uid)) is False  # idempotent
    assert len([m for m in mail.outbox if "Welcome" in m.subject]) == 1


def test_receipt_email_on_payment_and_not_duplicated_on_replay(
    ws, django_capture_on_commit_callbacks
):
    import json
    import time

    from billing.providers.mock import sign

    def deliver(event_id, payment_id):
        body = json.dumps(
            {
                "event_id": event_id,
                "type": "payment.succeeded",
                "workspace_id": str(ws.id),
                "plan": "pro",
                "payment_id": payment_id,
                "amount_minor": 1499,
                "currency": "USD",
            }
        ).encode()
        ts = int(time.time())
        return APIClient().post(
            "/api/billing/webhooks/mock/",
            body,
            content_type="application/json",
            HTTP_X_MOCK_TIMESTAMP=str(ts),
            HTTP_X_MOCK_SIGNATURE=sign(body, ts),
        )

    with django_capture_on_commit_callbacks(execute=True):
        deliver("evt_1", "pay_1")
    with django_capture_on_commit_callbacks(execute=True):
        deliver("evt_1", "pay_1")  # webhook replay
    receipts = [m for m in mail.outbox if "receipt" in m.subject]
    assert len(receipts) == 1 and "$14.99" in receipts[0].body and "Pro" in receipts[0].body
    from billing.models import Payment

    assert send_receipt_email(str(Payment.objects.get().pk)) is False


def test_failed_send_can_be_retried_without_duplicates(alice, monkeypatch):
    from django.core import mail as django_mail

    calls = {"n": 0}
    real = django_mail.send_mail

    def flaky(*a, **k):
        calls["n"] += 1
        if calls["n"] == 1:
            raise OSError("smtp down")
        return real(*a, **k)

    monkeypatch.setattr("channels.tasks.send_mail", flaky)
    mail.outbox.clear()
    EmailLog.objects.all().delete()
    with pytest.raises(OSError):
        send_welcome_email.__wrapped__(str(alice.pk))
    assert EmailLog.objects.get().status == "failed"
    assert send_welcome_email.__wrapped__(str(alice.pk)) is True
    assert EmailLog.objects.get().status == "sent" and len(mail.outbox) == 1


def test_digest_is_emailed_and_sent_to_telegram_once(api, ws):
    link_account(api, ws)
    api.put(
        f"/api/workspaces/{ws.id}/persona/",
        {"name": "Nora", "language": "en", "digest_enabled": True},
        format="json",
    )
    mail.outbox.clear()
    telegram.OUTBOX.clear()
    assert send_daily_digests() == 1
    assert [m.subject for m in mail.outbox] == ["Your daily digest from Nora"]
    assert "Nora here" in telegram.OUTBOX[0]["text"]
    api.put(
        f"/api/workspaces/{ws.id}/persona/",
        {"name": "Nora", "language": "en", "digest_enabled": False},
        format="json",
    )
    mail.outbox.clear()
    assert send_daily_digests() == 0 and mail.outbox == []
