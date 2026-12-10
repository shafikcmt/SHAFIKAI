"""Billing provider interface. M4 runs sandbox only: live endpoints are not wired at all."""

from dataclasses import dataclass

import httpx
from django.conf import settings

TIMEOUT = httpx.Timeout(15.0, connect=5.0)


class BillingError(Exception):
    """A provider refused or failed. The message is safe to show to the user."""


@dataclass(frozen=True)
class Checkout:
    url: str
    provider_ref: str = ""


def http_client() -> httpx.Client:
    """One place to build the HTTP client, so tests can swap in a mock transport."""
    return httpx.Client(timeout=TIMEOUT)


def require_sandbox() -> None:
    if settings.BILLING_MODE != "sandbox":
        raise BillingError("Online payment is not turned on yet.")


def provider_for(name: str):
    from . import paddle, sslcommerz

    return {"sslcommerz": sslcommerz, "paddle": paddle}[name]
