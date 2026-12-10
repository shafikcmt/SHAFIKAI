"""SSLCOMMERZ (BDT: bKash, Nagad, cards). Sandbox only.

SSLCOMMERZ has no recurring billing in its standard API, so each payment buys one month.
We never trust the browser redirect or the IPN body: every payment is confirmed server to
server with the Order Validation API, and tran_id, amount and currency must match our record.
"""

from decimal import Decimal

import httpx
from django.conf import settings

from .base import BillingError, Checkout, http_client, require_sandbox

SANDBOX = "https://sandbox.sslcommerz.com"


def _credentials() -> tuple[str, str]:
    store_id, password = settings.SSLCOMMERZ_STORE_ID, settings.SSLCOMMERZ_STORE_PASSWORD
    if not store_id or not password:
        raise BillingError("SSLCOMMERZ is not set up yet.")
    return store_id, password


def _amount(minor: int) -> str:
    return f"{Decimal(minor) / 100:.2f}"


def start_checkout(*, payment, user, plan_name: str, callback_base: str) -> Checkout:
    require_sandbox()
    store_id, password = _credentials()
    data = {
        "store_id": store_id,
        "store_passwd": password,
        "total_amount": _amount(payment.amount_minor),
        "currency": payment.currency,
        "tran_id": payment.tran_id,
        "success_url": f"{callback_base}/api/billing/sslcommerz/return/",
        "fail_url": f"{callback_base}/api/billing/sslcommerz/return/",
        "cancel_url": f"{callback_base}/api/billing/sslcommerz/return/",
        "ipn_url": f"{callback_base}/api/billing/sslcommerz/ipn/",
        # The gateway requires customer fields; we send only what the account has.
        "cus_name": (user.first_name or user.email)[:50],
        "cus_email": user.email,
        "cus_add1": "N/A",
        "cus_city": "N/A",
        "cus_postcode": "0000",
        "cus_country": "Bangladesh",
        "cus_phone": "N/A",
        "shipping_method": "NO",
        "product_name": f"{settings.APP_BRAND_NAME} {plan_name} (1 month)"[:255],
        "product_category": "Subscription",
        "product_profile": "non-physical-goods",
    }
    try:
        with http_client() as client:
            res = client.post(f"{SANDBOX}/gwprocess/v4/api.php", data=data)
        body = res.json()
    except (httpx.HTTPError, ValueError) as exc:
        raise BillingError("The payment gateway did not answer. Please try again.") from exc
    if body.get("status") != "SUCCESS" or not body.get("GatewayPageURL"):
        raise BillingError("The payment gateway refused this checkout.")
    return Checkout(url=body["GatewayPageURL"], provider_ref=body.get("sessionkey", ""))


def validate(val_id: str) -> dict:
    """Ask SSLCOMMERZ whether this payment is real. Returns its answer (status, tran_id, …)."""
    require_sandbox()
    store_id, password = _credentials()
    params = {"val_id": val_id, "store_id": store_id, "store_passwd": password, "format": "json"}
    try:
        with http_client() as client:
            res = client.get(f"{SANDBOX}/validator/api/validationserverAPI.php", params=params)
        return res.json()
    except (httpx.HTTPError, ValueError) as exc:
        raise BillingError("Could not confirm the payment with the gateway.") from exc


def matches(answer: dict, payment) -> bool:
    """True only for a valid, low-risk answer for exactly this payment."""
    try:
        amount = round(Decimal(str(answer.get("amount", "0"))) * 100)
    except ArithmeticError:
        return False
    return (
        answer.get("status") in {"VALID", "VALIDATED"}
        and answer.get("tran_id") == payment.tran_id
        and answer.get("currency") == payment.currency
        and amount == payment.amount_minor
        and str(answer.get("risk_level", "0")) == "0"
    )
