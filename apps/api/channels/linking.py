from __future__ import annotations

import hashlib
import hmac
import secrets
from datetime import timedelta

from django.conf import settings
from django.core.cache import cache
from django.db import transaction
from django.utils import timezone

from .models import LinkCode, TelegramLink

ALPHABET = "ABCDEFGHJKLMNPQRSTUVWXYZ23456789"  # no 0/O/1/I


def _hash(code: str) -> str:
    key = settings.SECRET_KEY.encode()
    return hmac.new(key, code.strip().upper().encode(), hashlib.sha256).hexdigest()


def create_code(workspace, user) -> tuple[str, int]:
    """Returns (plaintext code, ttl seconds). The plaintext is shown once and never stored."""
    code = "".join(secrets.choice(ALPHABET) for _ in range(8))
    ttl = settings.TELEGRAM_LINK_CODE_TTL_SECONDS
    LinkCode.objects.create(
        workspace=workspace,
        user=user,
        code_hash=_hash(code),
        expires_at=timezone.now() + timedelta(seconds=ttl),
    )
    return code, ttl


class LinkError(Exception):
    pass


def _attempts_exceeded(telegram_user_id: int) -> bool:
    key = f"tg_link_attempts:{telegram_user_id}"
    cache.add(key, 0, timeout=600)
    return cache.incr(key) > settings.TELEGRAM_LINK_MAX_ATTEMPTS


@transaction.atomic
def redeem(code: str, *, telegram_user_id: int, chat_id: int, username: str) -> TelegramLink:
    if _attempts_exceeded(telegram_user_id):
        raise LinkError("Too many attempts. Please wait 10 minutes and try again.")
    if TelegramLink.objects.filter(telegram_user_id=telegram_user_id).exists():
        raise LinkError("This Telegram account is already linked. Send /unlink first.")
    lc = (
        LinkCode.objects.select_for_update()
        .filter(code_hash=_hash(code), used_at__isnull=True, expires_at__gt=timezone.now())
        .first()
    )
    if lc is None:
        raise LinkError("That code is invalid or has expired. Generate a new one in the app.")
    lc.used_at = timezone.now()
    lc.save(update_fields=["used_at"])
    return TelegramLink.objects.create(
        workspace=lc.workspace,
        user=lc.user,
        telegram_user_id=telegram_user_id,
        chat_id=chat_id,
        username=username[:64],
    )
