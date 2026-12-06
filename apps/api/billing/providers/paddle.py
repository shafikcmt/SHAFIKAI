"""Paddle Billing (sandbox) adapter. USD.

Signature header: `Paddle-Signature: ts=<unix>;h1=<hex>` where h1 = HMAC-SHA256(secret, "<ts>:<raw body>").
Must be validated against the real Paddle sandbox before any live use.
"""

from __future__ import annotations

import hashlib
import hmac
import json
from datetime import datetime

from django.conf import settings

from billing import http

from .base import Checkout, ParsedEvent, WebhookError

SANDBOX_API = "https://sandbox-api.paddle.com"


class PaddleProvider:
    name = "paddle"

    def create_checkout(self, workspace, plan, currency, return_url) -> Checkout:
        price_id = settings.PADDLE_PRICE_IDS.get(plan.code)
        if currency != "USD" or not price_id or not settings.PADDLE_API_KEY:
            raise ValueError("Paddle sandbox is not configured for this plan")
        data = http.post(
            f"{SANDBOX_API}/transactions",
            headers={"Authorization": f"Bearer {settings.PADDLE_API_KEY}"},
            json={
                "items": [{"price_id": price_id, "quantity": 1}],
                "custom_data": {"workspace_id": str(workspace.id), "plan": plan.code},
                "checkout": {"url": return_url},
            },
        )["data"]
        return Checkout(url=data["checkout"]["url"], provider_ref=data["id"])

    def parse_webhook(self, headers, body, now: datetime) -> ParsedEvent:
        header = headers.get("Paddle-Signature", "")
        parts = dict(p.split("=", 1) for p in header.split(";") if "=" in p)
        try:
            ts = int(parts["ts"])
            given = parts["h1"]
        except (KeyError, ValueError) as exc:
            raise WebhookError("Missing signature") from exc
        if abs(now.timestamp() - ts) > settings.BILLING_WEBHOOK_TOLERANCE_SECONDS:
            raise WebhookError("Stale timestamp")
        expected = hmac.new(
            settings.PADDLE_WEBHOOK_SECRET.encode(), f"{ts}:".encode() + body, hashlib.sha256
        ).hexdigest()
        if not settings.PADDLE_WEBHOOK_SECRET or not hmac.compare_digest(expected, given):
            raise WebhookError("Bad signature")
        try:
            d = json.loads(body)
            data = d["data"]
            custom = data.get("custom_data") or {}
            kind = {
                "transaction.completed": "payment.succeeded",
                "transaction.payment_failed": "payment.failed",
                "subscription.canceled": "subscription.canceled",
            }.get(d["event_type"])
            if kind is None:
                raise WebhookError("Unsupported event")
            totals = (data.get("details") or {}).get("totals") or {}
            return ParsedEvent(
                event_id=d["event_id"],
                type=kind,
                workspace_id=custom["workspace_id"],
                plan_code=custom["plan"],
                provider_payment_id=data["id"],
                amount_minor=int(totals.get("total", 0)),
                currency=data.get("currency_code", "USD"),
                provider_ref=data["id"],
                raw=d,
            )
        except (KeyError, ValueError, TypeError) as exc:
            raise WebhookError("Malformed payload") from exc
