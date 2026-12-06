"""SSLCOMMERZ (sandbox) adapter. BDT.

IPN is form-encoded and has no timestamp, so replay protection is: (1) verify_sign check,
(2) a server-to-server validation call with `val_id`, and (3) idempotency on the transaction id.
verify_sign = md5 of the `verify_key` fields (sorted, k=v joined by &) plus store_passwd=md5(password).
Must be validated against the real SSLCOMMERZ sandbox before any live use.
"""

from __future__ import annotations

import hashlib
import hmac
from datetime import datetime
from urllib.parse import parse_qsl

from django.conf import settings

from billing import http

from .base import Checkout, ParsedEvent, WebhookError

SESSION_URL = "https://sandbox.sslcommerz.com/gwprocess/v4/api.php"
VALIDATE_URL = "https://sandbox.sslcommerz.com/validator/api/validationserverAPI.php"


def compute_verify_sign(fields: dict[str, str], password: str) -> str:
    keys = [k for k in fields.get("verify_key", "").split(",") if k]
    data = {k: fields.get(k, "") for k in keys}
    data["store_passwd"] = hashlib.md5(password.encode(), usedforsecurity=False).hexdigest()  # noqa: S324 (provider spec)
    joined = "&".join(f"{k}={data[k]}" for k in sorted(data))
    return hashlib.md5(joined.encode(), usedforsecurity=False).hexdigest()  # noqa: S324 (provider spec)


def validate_with_gateway(val_id: str) -> dict:
    return http.post(
        VALIDATE_URL,
        data={
            "val_id": val_id,
            "store_id": settings.SSLCOMMERZ_STORE_ID,
            "store_passwd": settings.SSLCOMMERZ_STORE_PASSWORD,
            "format": "json",
        },
    )


class SslcommerzProvider:
    name = "sslcommerz"

    def create_checkout(self, workspace, plan, currency, return_url) -> Checkout:
        if currency != "BDT" or not settings.SSLCOMMERZ_STORE_ID:
            raise ValueError("SSLCOMMERZ sandbox is not configured")
        tran_id = f"{workspace.id.hex[:12]}-{plan.code}-{int(datetime.now().timestamp())}"
        data = http.post(
            SESSION_URL,
            data={
                "store_id": settings.SSLCOMMERZ_STORE_ID,
                "store_passwd": settings.SSLCOMMERZ_STORE_PASSWORD,
                "total_amount": f"{plan.price_bdt_minor / 100:.2f}",
                "currency": "BDT",
                "tran_id": tran_id,
                "success_url": return_url,
                "fail_url": return_url,
                "cancel_url": return_url,
                "product_name": plan.name,
                "product_category": "subscription",
                "product_profile": "non-physical-goods",
                "cus_name": "Customer",
                "cus_email": "customer@example.com",
                "cus_add1": "Dhaka",
                "cus_city": "Dhaka",
                "cus_country": "Bangladesh",
                "cus_phone": "01700000000",
                "shipping_method": "NO",
                "num_of_item": 1,
                "value_a": str(workspace.id),
                "value_b": plan.code,
            },
        )
        if data.get("status") != "SUCCESS":
            raise ValueError("SSLCOMMERZ did not create a session")
        return Checkout(url=data["GatewayPageURL"], provider_ref=tran_id)

    def parse_webhook(self, headers, body, now: datetime) -> ParsedEvent:
        fields = dict(parse_qsl(body.decode(), keep_blank_values=True))
        password = settings.SSLCOMMERZ_STORE_PASSWORD
        given = fields.get("verify_sign", "")
        if (
            not password
            or not given
            or not hmac.compare_digest(compute_verify_sign(fields, password), given)
        ):
            raise WebhookError("Bad signature")
        try:
            status = fields["status"]
            tran_id = fields["tran_id"]
            if status in {"VALID", "VALIDATED"}:
                check = validate_with_gateway(fields["val_id"])
                if (
                    check.get("status") not in {"VALID", "VALIDATED"}
                    or check.get("tran_id") != tran_id
                ):
                    raise WebhookError("Gateway validation failed")
                kind = "payment.succeeded"
            elif status in {"FAILED", "CANCELLED", "UNATTEMPTED", "EXPIRED"}:
                kind = "payment.failed"
            else:
                raise WebhookError("Unsupported status")
            amount = round(float(fields.get("amount", "0")) * 100)
            return ParsedEvent(
                event_id=f"{tran_id}:{status}",
                type=kind,
                workspace_id=fields["value_a"],
                plan_code=fields["value_b"],
                provider_payment_id=tran_id,
                amount_minor=amount,
                currency=fields.get("currency", "BDT"),
                provider_ref=tran_id,
                raw={k: v for k, v in fields.items() if "pass" not in k},
            )
        except (KeyError, ValueError, TypeError) as exc:
            raise WebhookError("Malformed payload") from exc
