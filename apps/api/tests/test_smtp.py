"""Email delivery over a REAL SMTP conversation (aiosmtpd on localhost) through Django's SMTP backend.
This verifies our code and failure handling against the protocol; it is NOT a test of a real provider."""

import smtplib
import socket
from datetime import timedelta

import pytest
from aiosmtpd.controller import Controller
from django.utils import timezone

from channels.models import EmailLog
from channels.tasks import send_password_reset_email, send_welcome_email

pytestmark = pytest.mark.django_db


class Inbox:
    def __init__(self, reject_rcpt=False, require_auth=False):
        self.messages, self.reject_rcpt = [], reject_rcpt

    async def handle_RCPT(self, server, session, envelope, address, rcpt_options):
        if self.reject_rcpt:
            return "550 5.1.1 mailbox unavailable"
        envelope.rcpt_tos.append(address)
        return "250 OK"

    async def handle_DATA(self, server, session, envelope):
        self.messages.append(envelope)
        return "250 queued"


def free_port():
    with socket.socket() as s:
        s.bind(("127.0.0.1", 0))
        return s.getsockname()[1]


@pytest.fixture
def smtp(settings):
    port = free_port()
    inbox = Inbox()
    ctl = Controller(inbox, hostname="127.0.0.1", port=port)
    ctl.start()
    settings.EMAIL_BACKEND = "django.core.mail.backends.smtp.EmailBackend"
    settings.EMAIL_HOST, settings.EMAIL_PORT = "127.0.0.1", port
    settings.EMAIL_USE_SSL = False
    settings.EMAIL_HOST_USER = settings.EMAIL_HOST_PASSWORD = ""
    settings.EMAIL_TIMEOUT = 3
    yield inbox, ctl, port
    try:
        ctl.stop()
    except Exception:  # already stopped by the test
        pass


def test_welcome_email_is_delivered_over_smtp(smtp, alice):
    inbox, _, _ = smtp
    assert send_welcome_email(str(alice.pk)) is True
    assert len(inbox.messages) == 1
    env = inbox.messages[0]
    text = env.content.decode()
    assert env.rcpt_tos == ["alice@example.com"] and "Subject: Welcome to" in text
    assert EmailLog.objects.get().status == "sent"
    assert send_welcome_email(str(alice.pk)) is False  # idempotent: not sent twice
    assert len(inbox.messages) == 1


def test_password_reset_email_carries_a_working_link_over_smtp(smtp, alice, api):
    inbox, _, _ = smtp
    assert send_password_reset_email(str(alice.pk)) is True
    body = inbox.messages[0].content.decode()
    assert "/reset-password?uid=" in body and "token=" in body


def test_recipient_rejected_marks_failed_then_a_retry_succeeds(smtp, alice):
    inbox, _, _ = smtp
    inbox.reject_rcpt = True
    with pytest.raises(smtplib.SMTPRecipientsRefused):
        send_welcome_email(str(alice.pk))
    assert EmailLog.objects.get().status == "failed" and inbox.messages == []
    inbox.reject_rcpt = False  # provider recovers; the Celery retry succeeds exactly once
    assert send_welcome_email(str(alice.pk)) is True
    assert EmailLog.objects.get().status == "sent" and len(inbox.messages) == 1


def test_smtp_server_down_fails_cleanly_without_losing_the_email(smtp, alice, settings):
    inbox, ctl, port = smtp
    ctl.stop()  # connection refused
    with pytest.raises(OSError):
        send_welcome_email(str(alice.pk))
    assert EmailLog.objects.get().status == "failed"
    ctl2 = Controller(inbox, hostname="127.0.0.1", port=port)
    ctl2.start()
    try:
        assert send_welcome_email(str(alice.pk)) is True
        assert len(inbox.messages) == 1
    finally:
        ctl2.stop()


def test_worker_that_died_mid_send_does_not_block_the_email_forever(smtp, alice):
    inbox, _, _ = smtp
    EmailLog.objects.create(
        idempotency_key=f"welcome:{alice.pk}", kind="welcome", user=alice, status="sending"
    )
    assert send_welcome_email(str(alice.pk)) is False  # another worker may legitimately be sending
    EmailLog.objects.update(updated_at=timezone.now() - timedelta(minutes=11))
    assert send_welcome_email(str(alice.pk)) is True  # stuck "sending" is recovered
    assert len(inbox.messages) == 1


def test_signup_does_not_fail_when_smtp_is_down(api, settings, django_capture_on_commit_callbacks):
    settings.EMAIL_BACKEND = "django.core.mail.backends.smtp.EmailBackend"
    settings.EMAIL_HOST, settings.EMAIL_PORT, settings.EMAIL_USE_SSL = (
        "127.0.0.1",
        free_port(),
        False,
    )
    settings.CELERY_TASK_EAGER_PROPAGATES = False
    with django_capture_on_commit_callbacks(execute=True):
        r = api.post(
            "/api/auth/signup/", {"email": "newbie@example.com", "password": "Str0ng-pass-phrase-9"}
        )
    assert r.status_code == 201  # account creation never depends on the mail provider


def test_send_test_email_command_reports_success_and_failures(smtp, settings):
    from io import StringIO

    from django.core.management import CommandError, call_command

    inbox, ctl, _ = smtp
    out = StringIO()
    call_command("send_test_email", "ops@example.com", stdout=out)
    assert "SMTP CHECK: PASS" in out.getvalue() and len(inbox.messages) == 1
    inbox.reject_rcpt = True
    with pytest.raises(CommandError, match="SMTP send failed"):
        call_command("send_test_email", "ops@example.com", stdout=StringIO())
    ctl.stop()
    with pytest.raises(CommandError, match="SMTP send failed"):
        call_command("send_test_email", "ops@example.com", stdout=StringIO())
    settings.EMAIL_BACKEND = "django.core.mail.backends.console.EmailBackend"
    with pytest.raises(CommandError, match="console"):
        call_command("send_test_email", "ops@example.com", stdout=StringIO())
