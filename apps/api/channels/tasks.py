from __future__ import annotations

import logging
from datetime import timedelta

from celery import shared_task
from django.conf import settings
from django.core.mail import send_mail
from django.db import transaction
from django.utils import timezone

from . import emails
from .models import EmailLog

log = logging.getLogger(__name__)
SENDING_TIMEOUT = timedelta(minutes=10)


def _send_once(key: str, kind: str, user, subject: str, body: str) -> bool:
    """Send at most once per idempotency key. A previously *failed* send may be retried."""
    if not user.email:
        return False
    with transaction.atomic():
        row, created = EmailLog.objects.select_for_update().get_or_create(
            idempotency_key=key, defaults={"kind": kind, "user": user, "status": "sending"}
        )
        if not created:
            stale = row.status == "sending" and row.updated_at < timezone.now() - SENDING_TIMEOUT
            if row.status != "failed" and not stale:
                return False  # already sent, or another worker is sending it
            # failed, or a worker died mid-send (stuck "sending"): retry
            row.status = "sending"
            row.save(update_fields=["status"])
    try:
        send_mail(subject, body, None, [user.email], fail_silently=False)
    except Exception:
        row.status = "failed"
        row.save(update_fields=["status"])
        raise
    row.status = "sent"
    row.save(update_fields=["status"])
    return True


@shared_task(autoretry_for=(Exception,), retry_backoff=True, max_retries=3)
def send_welcome_email(user_id) -> bool:
    from accounts.models import User

    user = User.objects.filter(pk=user_id).first()
    if user is None:
        return False
    return _send_once(f"welcome:{user.pk}", "welcome", user, *emails.welcome(user))


@shared_task(autoretry_for=(Exception,), retry_backoff=True, max_retries=3)
def send_password_reset_email(user_id) -> bool:
    """Token is generated here, never put on the broker. Not idempotent-keyed: each request may mail."""
    from django.contrib.auth.tokens import default_token_generator
    from django.core.mail import send_mail
    from django.utils.encoding import force_bytes
    from django.utils.http import urlsafe_base64_encode

    from accounts.models import User

    user = User.objects.filter(pk=user_id, is_active=True).first()
    if user is None:
        return False
    uid = urlsafe_base64_encode(force_bytes(user.pk))
    link = f"{settings.WEB_ORIGIN}/reset-password?uid={uid}&token={default_token_generator.make_token(user)}"
    send_mail(
        f"Reset your {settings.APP_BRAND_NAME} password",
        f"Use this link to reset your password:\n{link}\n\nIf you did not ask for this, ignore this email.\n",
        None,
        [user.email],
    )
    return True


@shared_task(autoretry_for=(Exception,), retry_backoff=True, max_retries=3)
def send_receipt_email(payment_id) -> bool:
    from billing.models import Payment
    from workspaces.models import Membership, Role

    payment = Payment.objects.select_related("plan", "workspace").filter(pk=payment_id).first()
    if payment is None or payment.status != "succeeded":
        return False
    owner = (
        Membership.objects.filter(workspace=payment.workspace, role=Role.OWNER)
        .select_related("user")
        .first()
    )
    if owner is None:
        return False
    return _send_once(f"receipt:{payment.pk}", "receipt", owner.user, *emails.receipt(payment))


def deliver_digest(persona, digest) -> int:
    """Email the workspace owner and message linked Telegram chats. Returns deliveries made."""
    from workspaces.models import Membership, Role

    from . import telegram
    from .models import TelegramLink

    n = 0
    owner = (
        Membership.objects.filter(workspace=persona.workspace, role=Role.OWNER)
        .select_related("user")
        .first()
    )
    if owner and _send_once(
        f"digest:{digest.pk}", "digest", owner.user, *emails.digest(persona, digest.content)
    ):
        n += 1
    for link in TelegramLink.objects.filter(workspace=persona.workspace):
        try:
            telegram.send_message(link.chat_id, digest.content)
            n += 1
        except Exception:
            log.exception("digest telegram delivery failed")
    return n
