from __future__ import annotations

import base64
import hashlib
import re
import secrets
from datetime import timedelta
from urllib.parse import urlsplit

from django.conf import settings
from django.db import transaction
from django.utils import timezone

from audit.services import record
from billing.models import Plan

from .models import AuthCode, Device

CHALLENGE_RE = re.compile(r"^[A-Za-z0-9_-]{43}$")  # base64url(sha256) without padding
VERIFIER_RE = re.compile(r"^[A-Za-z0-9._~-]{43,128}$")  # RFC 7636


class DesktopAuthError(Exception):
    def __init__(self, detail: str, status: int = 400, code: str = "invalid_request"):
        super().__init__(detail)
        self.detail, self.status, self.code = detail, status, code


def hash_secret(value: str) -> str:
    return hashlib.sha256(value.encode()).hexdigest()


def s256(verifier: str) -> str:
    digest = hashlib.sha256(verifier.encode()).digest()
    return base64.urlsafe_b64encode(digest).rstrip(b"=").decode()


def validate_redirect_uri(uri: str) -> str:
    """Loopback only (RFC 8252): http://127.0.0.1:<port>/callback. Never a remote or custom URL."""
    parts = urlsplit(uri)
    try:
        port = parts.port
    except ValueError:
        port = None
    ok = (
        parts.scheme == "http"
        and parts.hostname == "127.0.0.1"
        and port is not None
        and 1024 <= port <= 65535
        and parts.path == "/callback"
        and not parts.query
        and not parts.fragment
        and not parts.username
        and not parts.password
    )
    if not ok:
        raise DesktopAuthError("redirect_uri must be http://127.0.0.1:<port>/callback.")
    return uri


def device_limit(workspace) -> int:
    plan = Plan.objects.filter(code=workspace.plan).first()
    return plan.device_limit if plan else 1


def active_devices(workspace):
    return Device.objects.filter(workspace=workspace, revoked_at__isnull=True)


def check_device_capacity(workspace) -> None:
    limit = device_limit(workspace)
    if active_devices(workspace).count() >= limit:
        raise DesktopAuthError(
            f"Your plan allows {limit} desktop device(s). Revoke one or upgrade.",
            status=403,
            code="device_limit",
        )


def issue_code(*, workspace, user, challenge: str) -> str:
    if not CHALLENGE_RE.match(challenge):
        raise DesktopAuthError("Invalid code_challenge.")
    check_device_capacity(workspace)
    code = secrets.token_urlsafe(32)
    AuthCode.objects.create(
        code_hash=hash_secret(code),
        challenge=challenge,
        workspace=workspace,
        user=user,
        expires_at=timezone.now() + timedelta(seconds=settings.DESKTOP_AUTH_CODE_TTL_SECONDS),
    )
    return code


def exchange_code(*, code: str, verifier: str, name: str, platform: str, request=None):
    """Consume the code (single use) and mint a device. Returns (device, raw_token)."""
    if not VERIFIER_RE.match(verifier or ""):
        raise DesktopAuthError("Invalid code_verifier.")
    with transaction.atomic():  # commits even when the verifier is wrong: a guess burns the code
        row = AuthCode.objects.select_for_update().filter(code_hash=hash_secret(code or "")).first()
        if row is None or row.used_at is not None or row.expires_at < timezone.now():
            raise DesktopAuthError("Invalid or expired code.", code="invalid_grant")
        row.used_at = timezone.now()
        row.save(update_fields=["used_at"])
        verified = secrets.compare_digest(s256(verifier), row.challenge)
    if not verified:
        raise DesktopAuthError("Invalid or expired code.", code="invalid_grant")
    return _create_device(row, name, platform, request)


@transaction.atomic
def _create_device(row: AuthCode, name: str, platform: str, request):
    # Serialize concurrent activations per workspace so the limit can't be raced.
    from workspaces.models import Workspace

    workspace = Workspace.objects.select_for_update().get(pk=row.workspace_id)
    check_device_capacity(workspace)
    raw = "sdt_" + secrets.token_urlsafe(40)
    device = Device.objects.create(
        workspace=workspace,
        user=row.user,
        name=(name or "Windows PC")[:80],
        platform=(platform or "windows")[:32],
        token_hash=hash_secret(raw),
    )
    record(
        "device.activated",
        request=request,
        actor=row.user,
        workspace=workspace,
        device=str(device.id),
        platform=device.platform,
    )
    return device, raw


def revoke(device: Device, *, actor, request=None) -> Device:
    if device.revoked_at is None:
        device.revoked_at = timezone.now()
        device.save(update_fields=["revoked_at"])
        record(
            "device.revoked",
            request=request,
            actor=actor,
            workspace=device.workspace,
            device=str(device.id),
        )
    return device
