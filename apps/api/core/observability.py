"""Error tracking (Sentry-compatible). Off unless SENTRY_DSN is set. Privacy first: no PII, no
request bodies, cookies or auth headers ever leave the server."""

from __future__ import annotations

import logging
import re

log = logging.getLogger(__name__)

_SECRET = re.compile(
    r"(password|passwd|secret|token|api[_-]?key|authorization|cookie|csrf|session|invite|code|verifier)",
    re.I,
)
_BEARER = re.compile(r"(sdt_|sk-)[A-Za-z0-9_\-]{6,}")


def _scrub(value, depth=0):
    if depth > 6:
        return "[truncated]"
    if isinstance(value, dict):
        return {
            k: "[redacted]" if _SECRET.search(str(k)) else _scrub(v, depth + 1)
            for k, v in value.items()
        }
    if isinstance(value, list | tuple):
        return [_scrub(v, depth + 1) for v in value]
    if isinstance(value, str):
        return _BEARER.sub("[redacted]", value)
    return value


def before_send(event, hint):
    req = event.get("request")
    if req:
        req.pop("data", None)  # request bodies (passwords, invite codes, keys)
        req.pop("cookies", None)
        req.pop("query_string", None)  # reset links carry tokens in the query
        req["headers"] = _scrub(req.get("headers", {}))
    event.pop("user", None)
    event.pop("server_name", None)
    return _scrub(event)


def init(dsn: str, environment: str = "", release: str = "") -> bool:
    if not dsn:
        return False
    import sentry_sdk
    from sentry_sdk.integrations.celery import CeleryIntegration
    from sentry_sdk.integrations.django import DjangoIntegration

    sentry_sdk.init(
        dsn=dsn,
        environment=environment or None,
        release=release or None,
        integrations=[DjangoIntegration(), CeleryIntegration()],
        send_default_pii=False,
        max_request_body_size="never",
        traces_sample_rate=0.0,
        before_send=before_send,
    )
    log.info("error tracking enabled")
    return True
