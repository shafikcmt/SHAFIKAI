from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime
from typing import Protocol


class WebhookError(Exception):
    """Bad signature, stale timestamp or malformed payload. Mapped to HTTP 400."""


@dataclass(frozen=True)
class Checkout:
    url: str
    provider_ref: str


@dataclass(frozen=True)
class ParsedEvent:
    event_id: str
    type: str  # payment.succeeded | payment.failed | subscription.canceled
    workspace_id: str
    plan_code: str
    provider_payment_id: str = ""
    amount_minor: int = 0
    currency: str = ""
    provider_ref: str = ""
    raw: dict | None = None


class BillingProvider(Protocol):
    name: str

    def create_checkout(self, workspace, plan, currency: str, return_url: str) -> Checkout: ...

    def parse_webhook(self, headers: dict, body: bytes, now: datetime) -> ParsedEvent: ...
