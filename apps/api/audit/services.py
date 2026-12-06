from __future__ import annotations

from typing import Any

from .models import AuditEvent

SENSITIVE_PARTS = ("password", "token", "secret", "key", "authorization", "cookie")
MAX_DEPTH = 4


def redact(value: Any, depth: int = 0) -> Any:
    """Recursively replace values of sensitive-looking keys. Never store secrets in audit."""
    if depth > MAX_DEPTH:
        return "[truncated]"
    if isinstance(value, dict):
        return {
            str(k): "[redacted]"
            if any(p in str(k).lower() for p in SENSITIVE_PARTS)
            else redact(v, depth + 1)
            for k, v in value.items()
        }
    if isinstance(value, list | tuple):
        return [redact(v, depth + 1) for v in value]
    if isinstance(value, str | int | float | bool) or value is None:
        return value
    return str(value)


def client_ip(request) -> str | None:
    return request.META.get("REMOTE_ADDR") if request is not None else None


def record(action: str, *, request=None, actor=None, workspace=None, **metadata) -> AuditEvent:
    return AuditEvent.objects.create(
        action=action,
        actor=actor if getattr(actor, "pk", None) else None,
        workspace=workspace,
        metadata=redact(metadata),
        ip_address=client_ip(request),
    )
