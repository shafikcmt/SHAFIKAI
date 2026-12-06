"""Sandbox-only provider for dev/tests. Signature scheme mirrors Paddle's (timestamp + HMAC)."""

from __future__ import annotations

import hashlib
import hmac
import json
from datetime import datetime

from django.conf import settings

from .base import Checkout, ParsedEvent, WebhookError


def sign(body: bytes, ts: int, secret: str | None = None) -> str:
    secret = secret or settings.BILLING_MOCK_WEBHOOK_SECRET
    return hmac.new(secret.encode(), f"{ts}:".encode() + body, hashlib.sha256).hexdigest()


class MockProvider:
    name = "mock"

    def create_checkout(self, workspace, plan, currency, return_url) -> Checkout:
        ref = f"mock_{workspace.id.hex[:8]}_{plan.code}"
        return Checkout(
            url=f"{return_url}?ref={ref}&plan={plan.code}&currency={currency}", provider_ref=ref
        )

    def parse_webhook(self, headers, body, now: datetime) -> ParsedEvent:
        try:
            ts = int(headers.get("X-Mock-Timestamp", ""))
        except ValueError as exc:
            raise WebhookError("Missing timestamp") from exc
        if abs(now.timestamp() - ts) > settings.BILLING_WEBHOOK_TOLERANCE_SECONDS:
            raise WebhookError("Stale timestamp")
        if not settings.BILLING_MOCK_WEBHOOK_SECRET:
            raise WebhookError("Mock provider has no secret configured")
        expected = sign(body, ts)
        if not hmac.compare_digest(expected, headers.get("X-Mock-Signature", "")):
            raise WebhookError("Bad signature")
        try:
            d = json.loads(body)
            return ParsedEvent(
                event_id=d["event_id"],
                type=d["type"],
                workspace_id=d["workspace_id"],
                plan_code=d["plan"],
                provider_payment_id=d.get("payment_id", ""),
                amount_minor=int(d.get("amount_minor", 0)),
                currency=d.get("currency", ""),
                provider_ref=d.get("provider_ref", ""),
                raw=d,
            )
        except (KeyError, ValueError, TypeError) as exc:
            raise WebhookError("Malformed payload") from exc
