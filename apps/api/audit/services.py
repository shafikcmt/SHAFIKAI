from typing import Any

from .models import AuditEvent

SENSITIVE_KEYS = ("password", "token", "secret", "key", "otp", "code", "cookie", "authorization")


def redact(value: Any) -> Any:
    if isinstance(value, dict):
        return {
            k: "[redacted]" if any(s in str(k).lower() for s in SENSITIVE_KEYS) else redact(v)
            for k, v in value.items()
        }
    if isinstance(value, list):
        return [redact(v) for v in value]
    return value


def client_ip(request) -> str | None:
    # Behind a proxy in production, Django's SECURE_PROXY_SSL_HEADER setup and a trusted proxy
    # should set REMOTE_ADDR; we do not trust X-Forwarded-For blindly here.
    return request.META.get("REMOTE_ADDR") if request is not None else None


def record(action: str, *, request=None, actor=None, workspace=None, **payload: Any) -> AuditEvent:
    if actor is None and request is not None and request.user.is_authenticated:
        actor = request.user
    return AuditEvent.objects.create(
        action=action,
        actor=actor,
        workspace=workspace,
        ip_address=client_ip(request),
        payload=redact(payload),
    )
