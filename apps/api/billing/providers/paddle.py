"""Paddle Billing (USD, merchant of record). Sandbox only.

Checkout: we create a transaction for the plan's Paddle price with our workspace id in
custom_data, and send the user to Paddle's hosted checkout. Paddle then owns renewals and
tells us about every change through signed webhooks.
"""

import hashlib
import hmac
import time

import httpx
from django.conf import settings

from .base import BillingError, Checkout, http_client, require_sandbox

SANDBOX = "https://sandbox-api.paddle.com"


def start_checkout(*, payment, user, plan_name: str, callback_base: str) -> Checkout:
    require_sandbox()
    if not settings.PADDLE_API_KEY:
        raise BillingError("Paddle is not set up yet.")
    if not payment.price.provider_price_id:
        raise BillingError("This price is not linked to Paddle yet.")
    body = {
        "items": [{"price_id": payment.price.provider_price_id, "quantity": 1}],
        "custom_data": {"workspace_id": str(payment.workspace_id), "tran_id": payment.tran_id},
        "customer": {"email": user.email},
    }
    try:
        with http_client() as client:
            res = client.post(
                f"{SANDBOX}/transactions",
                json=body,
                headers={"Authorization": f"Bearer {settings.PADDLE_API_KEY}"},
            )
        data = res.json().get("data") or {}
    except (httpx.HTTPError, ValueError) as exc:
        raise BillingError("Paddle did not answer. Please try again.") from exc
    url = (data.get("checkout") or {}).get("url")
    if res.status_code >= 400 or not url:
        raise BillingError("Paddle refused this checkout.")
    return Checkout(url=url, provider_ref=data.get("id", ""))


def verify_signature(header: str, raw_body: bytes, *, now: float | None = None) -> bool:
    """Check `Paddle-Signature: ts=…;h1=…` (HMAC-SHA256 of "ts:body") and its age."""
    secret = settings.PADDLE_WEBHOOK_SECRET
    if not secret or not header:
        return False
    parts: dict[str, list[str]] = {}
    for item in header.split(";"):
        key, _, value = item.strip().partition("=")
        parts.setdefault(key, []).append(value)
    try:
        ts = int(parts["ts"][0])
    except (KeyError, ValueError):
        return False
    now = time.time() if now is None else now
    if abs(now - ts) > settings.PADDLE_WEBHOOK_TOLERANCE_SECONDS:
        return False
    expected = hmac.new(secret.encode(), f"{ts}:".encode() + raw_body, hashlib.sha256).hexdigest()
    return any(hmac.compare_digest(expected, sig) for sig in parts.get("h1", []))
