"""Invite-only registration (private beta). Enforced server-side in the signup endpoint."""

from __future__ import annotations

import hashlib
import secrets
from datetime import timedelta

from django.conf import settings
from django.utils import timezone

from .models import Invite


class InviteError(Exception):
    """One generic message for every failure: never reveal which emails are invited."""

    message = "A valid invite is required to sign up."


def registration_mode() -> str:
    return settings.REGISTRATION_MODE


def _hash(code: str) -> str:
    return hashlib.sha256(code.strip().encode()).hexdigest()


def create_invite(email: str, *, days: int = 7, created_by=None) -> tuple[Invite, str]:
    code = secrets.token_urlsafe(18)
    invite = Invite.objects.create(
        email=email.strip().lower(),
        code_hash=_hash(code),
        created_by=created_by,
        expires_at=timezone.now() + timedelta(days=days),
    )
    return invite, code  # the raw code is returned once and never stored


def consume(code: str, email: str, user) -> Invite:
    """Atomically burn the invite for this email. Call inside the signup transaction."""
    invite = Invite.objects.select_for_update().filter(code_hash=_hash(code or "")).first()
    if (
        invite is None
        or invite.used_at is not None
        or invite.revoked_at is not None
        or invite.expires_at < timezone.now()
        or invite.email != email.strip().lower()
    ):
        raise InviteError
    invite.used_at, invite.used_by = timezone.now(), user
    invite.save(update_fields=["used_at", "used_by"])
    return invite


def check(code: str, email: str) -> None:
    """Non-consuming pre-check so uninvited probes learn nothing about existing accounts."""
    invite = Invite.objects.filter(code_hash=_hash(code or "")).first()
    if (
        invite is None
        or invite.used_at is not None
        or invite.revoked_at is not None
        or invite.expires_at < timezone.now()
        or invite.email != email.strip().lower()
    ):
        raise InviteError
