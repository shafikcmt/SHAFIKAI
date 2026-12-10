"""Desktop sign-in (OAuth 2.0 device flow, RFC 8628), device tokens and revocation.

The desktop app never sees the user's password. It asks for a short code, the person
approves that code in the browser where they are already logged in, and the app then gets a
device token bound to one person and one workspace. Only a SHA-256 hash of each secret is
stored.
"""

import hashlib
import re
import secrets
from datetime import timedelta

from django.conf import settings
from django.db import transaction
from django.utils import timezone

from audit.services import record
from usage.services import PlanLimitReached, check_count_limit
from workspaces.models import Workspace

from .models import Device, DeviceActivation

CODE_ALPHABET = "BCDFGHJKLMNPQRSTVWXZ"  # no vowels, so codes never spell words
# "Shafik AI device", so a leaked token is easy to spot. A prefix, not a secret.
TOKEN_PREFIX = "sad_"  # noqa: S105


class DeviceFlowError(Exception):
    """An RFC 8628 token error: authorization_pending, slow_down, access_denied,
    expired_token, invalid_grant or device_limit."""

    def __init__(self, code: str, message: str = ""):
        super().__init__(message or code)
        self.code = code


def _hash(secret: str) -> str:
    return hashlib.sha256(secret.encode()).hexdigest()


def normalize_code(raw: str) -> str:
    letters = re.sub(r"[^A-Z]", "", (raw or "").upper())[:8]
    return f"{letters[:4]}-{letters[4:]}" if len(letters) == 8 else ""


def _new_user_code() -> str:
    for _ in range(10):
        letters = "".join(secrets.choice(CODE_ALPHABET) for _ in range(8))
        code = f"{letters[:4]}-{letters[4:]}"
        clash = DeviceActivation.objects.filter(
            user_code=code,
            status=DeviceActivation.Status.PENDING,
            expires_at__gt=timezone.now(),
        ).exists()
        if not clash:
            return code
    raise RuntimeError("Could not pick a free device code.")  # pragma: no cover


def verification_uri() -> str:
    return f"{settings.WEB_ORIGIN}/activate"


def start(*, name: str, platform: str) -> tuple[str, DeviceActivation]:
    """Begin a sign-in. Returns the secret device code (shown only to the app) and the row."""
    device_code = secrets.token_urlsafe(32)
    activation = DeviceActivation.objects.create(
        device_code_hash=_hash(device_code),
        user_code=_new_user_code(),
        name=name.strip()[:64],
        platform=platform,
        expires_at=timezone.now() + timedelta(seconds=settings.DEVICE_CODE_TTL_SECONDS),
    )
    return device_code, activation


def pending(user_code: str) -> DeviceActivation | None:
    code = normalize_code(user_code)
    if not code:
        return None
    return DeviceActivation.objects.filter(
        user_code=code,
        status=DeviceActivation.Status.PENDING,
        expires_at__gt=timezone.now(),
    ).first()


def active_devices(workspace: Workspace, user):
    return Device.objects.for_workspace(workspace).filter(user=user, revoked_at__isnull=True)


def _check_limit(workspace: Workspace, user) -> None:
    # Lock the workspace row so two approvals at once cannot both slip under the limit.
    Workspace.objects.select_for_update().get(pk=workspace.pk)
    check_count_limit(
        workspace,
        field="max_devices",
        current=active_devices(workspace, user).count(),
        label="desktop devices",
    )


def decide(*, user_code: str, user, workspace: Workspace, approve: bool, request=None):
    """Approve or deny a pending code. Raises PlanLimitReached when no device slot is free."""
    with transaction.atomic():
        activation = pending(user_code)
        if activation is None:
            return None
        activation = DeviceActivation.objects.select_for_update().get(pk=activation.pk)
        if activation.status != DeviceActivation.Status.PENDING:
            return None
        if approve:
            _check_limit(workspace, user)
        activation.status = (
            DeviceActivation.Status.APPROVED if approve else DeviceActivation.Status.DENIED
        )
        activation.user = user
        activation.workspace = workspace
        activation.save(update_fields=["status", "user", "workspace"])
    record(
        "device.approved" if approve else "device.denied",
        request=request,
        workspace=workspace,
        device_name=activation.name,
    )
    return activation


def exchange(device_code: str) -> tuple[str, Device]:
    """Trade an approved device code for a device token, exactly once."""
    now = timezone.now()
    error: DeviceFlowError | None = None
    # Errors are raised after the transaction, so the poll time and a denial are kept.
    with transaction.atomic():
        activation = (
            DeviceActivation.objects.select_for_update()
            .filter(device_code_hash=_hash(device_code or ""))
            .first()
        )
        status = activation.status if activation else None
        if activation is None or status == DeviceActivation.Status.USED:
            raise DeviceFlowError("invalid_grant", "Unknown or already used device code.")
        if status == DeviceActivation.Status.DENIED:
            raise DeviceFlowError("access_denied", "The sign-in was denied.")
        if status == DeviceActivation.Status.PENDING:
            if activation.expires_at <= now:
                raise DeviceFlowError("expired_token", "The code expired. Start again.")
            last = activation.last_polled_at
            too_soon = last is not None and (
                (now - last).total_seconds() < settings.DEVICE_POLL_INTERVAL_SECONDS
            )
            activation.last_polled_at = now
            activation.save(update_fields=["last_polled_at"])
            error = DeviceFlowError("slow_down" if too_soon else "authorization_pending")
        else:
            # Approved: re-check the limit, since another device may have signed in meanwhile.
            try:
                _check_limit(activation.workspace, activation.user)
            except PlanLimitReached as exc:
                activation.status = DeviceActivation.Status.DENIED
                activation.save(update_fields=["status"])
                error = DeviceFlowError("device_limit", str(exc))
            else:
                token = TOKEN_PREFIX + secrets.token_urlsafe(32)
                device = Device.objects.create(
                    workspace=activation.workspace,
                    user=activation.user,
                    name=activation.name,
                    platform=activation.platform,
                    token_hash=_hash(token),
                    last_seen_at=now,
                )
                activation.status = DeviceActivation.Status.USED
                activation.save(update_fields=["status"])
    if error is not None:
        raise error
    record("device.signed_in", actor=device.user, workspace=device.workspace, device=str(device.pk))
    return token, device


def device_for_token(token: str) -> Device | None:
    if not token.startswith(TOKEN_PREFIX):
        return None
    device = (
        Device.objects.select_related("user", "workspace")
        .filter(token_hash=_hash(token), revoked_at__isnull=True)
        .first()
    )
    if device is None or not device.user.is_active:
        return None
    now = timezone.now()
    if device.last_seen_at is None or (now - device.last_seen_at).total_seconds() > 60:
        Device.objects.filter(pk=device.pk).update(last_seen_at=now)
    return device


def revoke(device: Device, *, request=None) -> Device:
    if device.revoked_at is None:
        device.revoked_at = timezone.now()
        device.save(update_fields=["revoked_at"])
        record("device.revoked", request=request, workspace=device.workspace, device=str(device.pk))
    return device
