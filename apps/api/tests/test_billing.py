import hashlib
import hmac
import json
import time
from datetime import timedelta

import httpx
import pytest
from django.db import IntegrityError, transaction
from django.utils import timezone
from rest_framework.test import APIClient

from billing import services
from billing.models import CreditEntry, Payment, PlanPrice, Subscription, WebhookEvent
from billing.providers import paddle
from usage.models import Plan
from usage.services import plan_for
from workspaces.models import Membership, Role, Workspace

pytestmark = pytest.mark.django_db


@pytest.fixture(autouse=True)
def sandbox(settings):
    settings.BILLING_MODE = "sandbox"
    settings.SSLCOMMERZ_STORE_ID = "test_store"
    settings.SSLCOMMERZ_STORE_PASSWORD = "test_pass"
    settings.PADDLE_API_KEY = "pdl_test_key"
    settings.PADDLE_WEBHOOK_SECRET = "pdl_ntfset_secret"  # test-only value
    settings.BILLING_CALLBACK_BASE_URL = "https://api.example.test"
    settings.WEB_ORIGIN = "https://app.example.test"


@pytest.fixture
def gateway(monkeypatch):
    """Fake provider HTTP. Records requests; answers set per test."""
    state: dict = {"requests": [], "answers": {}}

    def handler(request: httpx.Request) -> httpx.Response:
        state["requests"].append(request)
        for path, answer in state["answers"].items():
            if path in request.url.path:
                return httpx.Response(200, json=answer)
        return httpx.Response(404, json={})

    for mod in ("sslcommerz", "paddle"):
        monkeypatch.setattr(
            f"billing.providers.{mod}.http_client",
            lambda: httpx.Client(transport=httpx.MockTransport(handler)),
        )
    return state


@pytest.fixture
def alice(make_user):
    return make_user(email="alice@example.com", name="Alice")


@pytest.fixture
def ws(alice) -> Workspace:
    return Workspace.objects.get(memberships__user=alice)


@pytest.fixture
def client(api: APIClient, alice) -> APIClient:
    api.force_authenticate(alice)
    return api


@pytest.fixture
def pro() -> Plan:
    return Plan.objects.create(
        code="pro", name="Pro", is_public=True, monthly_token_limit=5_000_000, max_skills=50
    )


@pytest.fixture
def bdt_price(pro) -> PlanPrice:
    return PlanPrice.objects.create(
        plan=pro, currency="BDT", provider="sslcommerz", amount_minor=99900
    )


@pytest.fixture
def usd_price(pro) -> PlanPrice:
    return PlanPrice.objects.create(
        plan=pro, currency="USD", provider="paddle", amount_minor=900, provider_price_id="pri_01pro"
    )


def checkout(client, ws, price):
    return client.post(
        f"/api/workspaces/{ws.id}/billing/checkout/", {"price_id": str(price.id)}, format="json"
    )


def valid_answer(payment: Payment, **over) -> dict:
    return {
        "status": "VALID",
        "tran_id": payment.tran_id,
        "amount": f"{payment.amount_minor / 100:.2f}",
        "currency": payment.currency,
        "risk_level": "0",
        "bank_tran_id": "BANK123",
        **over,
    }


# --- plans and overview ----------------------------------------------------------------------


def test_overview_lists_only_public_priced_plans(client, ws, bdt_price) -> None:
    Plan.objects.create(code="hidden", name="Hidden", is_public=True)  # no price
    body = client.get(f"/api/workspaces/{ws.id}/billing/").json()
    assert body["plan"]["code"] == "free"
    assert [p["code"] for p in body["plans"]] == ["pro"]
    assert body["plans"][0]["prices"][0]["amount_minor"] == 99900
    assert body["can_manage"] is True and body["credits"] == 0


def test_checkout_disabled_by_default(client, ws, bdt_price, settings) -> None:
    settings.BILLING_MODE = "disabled"
    res = checkout(client, ws, bdt_price)
    assert res.status_code == 409
    assert res.json()["code"] == "billing_unavailable"
    assert Payment.objects.get().status == Payment.Status.FAILED


def test_only_owner_or_admin_can_checkout(api, ws, bdt_price, make_user) -> None:
    member = make_user(email="m@example.com", name="M")
    Membership.objects.create(workspace=ws, user=member, role=Role.MEMBER)
    api.force_authenticate(member)
    assert checkout(api, ws, bdt_price).status_code == 403
    assert api.get(f"/api/workspaces/{ws.id}/billing/").json()["payments"] == []


def test_billing_never_leaks_across_workspaces(api, ws, bdt_price, make_user, client) -> None:
    bob = make_user(email="bob@example.com", name="Bob")
    api.force_authenticate(bob)
    assert api.get(f"/api/workspaces/{ws.id}/billing/").status_code == 404
    assert checkout(api, ws, bdt_price).status_code == 404


# --- SSLCOMMERZ ------------------------------------------------------------------------------


def test_sslcommerz_checkout_and_confirmed_payment(client, ws, bdt_price, gateway) -> None:
    gateway["answers"]["/gwprocess/v4/api.php"] = {
        "status": "SUCCESS",
        "GatewayPageURL": "https://sandbox.sslcommerz.com/pay/abc",
        "sessionkey": "SESS1",
    }
    res = checkout(client, ws, bdt_price)
    assert res.status_code == 200, res.content
    assert res.json()["url"] == "https://sandbox.sslcommerz.com/pay/abc"
    payment = Payment.objects.get()
    sent = dict(httpx.QueryParams(gateway["requests"][0].content.decode()))
    assert sent["total_amount"] == "999.00" and sent["currency"] == "BDT"
    assert sent["tran_id"] == payment.tran_id
    assert sent["ipn_url"] == "https://api.example.test/api/billing/sslcommerz/ipn/"

    gateway["answers"]["validationserverAPI"] = valid_answer(payment)
    anon = APIClient()
    ipn = anon.post(
        "/api/billing/sslcommerz/ipn/",
        {"status": "VALID", "tran_id": payment.tran_id, "val_id": "VAL1"},
    )
    assert ipn.status_code == 200
    payment.refresh_from_db()
    assert payment.status == Payment.Status.PAID
    sub = Subscription.objects.get(workspace=ws)
    assert sub.status == Subscription.Status.ACTIVE and sub.plan.code == "pro"
    assert plan_for(ws).code == "pro"

    # The browser return after the IPN does not pay twice or extend the month again.
    end = sub.current_period_end
    back = anon.post(
        "/api/billing/sslcommerz/return/",
        {"status": "VALID", "tran_id": payment.tran_id, "val_id": "VAL1"},
    )
    assert back.status_code == 303
    assert back["Location"] == "https://app.example.test/app/billing?payment=success"
    sub.refresh_from_db()
    assert sub.current_period_end == end


@pytest.mark.parametrize(
    "override",
    [
        {"amount": "1.00"},
        {"currency": "USD"},
        {"status": "INVALID_TRANSACTION"},
        {"risk_level": "1"},
        {"tran_id": "someone_else"},
    ],
)
def test_sslcommerz_rejects_mismatched_validation(ws, alice, bdt_price, gateway, override) -> None:
    payment = Payment.objects.create(
        workspace=ws,
        user=alice,
        price=bdt_price,
        provider="sslcommerz",
        tran_id="sa_x",
        amount_minor=99900,
        currency="BDT",
    )
    gateway["answers"]["validationserverAPI"] = valid_answer(payment, **override)
    services.confirm_sslcommerz(tran_id="sa_x", val_id="VAL")
    payment.refresh_from_db()
    assert payment.status == Payment.Status.FAILED
    assert not Subscription.objects.exists()
    assert plan_for(ws).code == "free"


def test_forged_ipn_without_gateway_confirmation_does_nothing(
    ws, alice, bdt_price, gateway
) -> None:
    Payment.objects.create(
        workspace=ws,
        user=alice,
        price=bdt_price,
        provider="sslcommerz",
        tran_id="sa_y",
        amount_minor=99900,
        currency="BDT",
    )
    # The validation API does not know this val_id.
    gateway["answers"]["validationserverAPI"] = {"status": "INVALID_TRANSACTION"}
    APIClient().post(
        "/api/billing/sslcommerz/ipn/", {"status": "VALID", "tran_id": "sa_y", "val_id": "fake"}
    )
    assert Payment.objects.get().status == Payment.Status.FAILED
    assert plan_for(ws).code == "free"


def test_cancelled_return_marks_payment(ws, alice, bdt_price) -> None:
    Payment.objects.create(
        workspace=ws,
        user=alice,
        price=bdt_price,
        provider="sslcommerz",
        tran_id="sa_z",
        amount_minor=99900,
        currency="BDT",
    )
    res = APIClient().post(
        "/api/billing/sslcommerz/return/", {"status": "CANCELLED", "tran_id": "sa_z"}
    )
    assert res["Location"].endswith("payment=canceled")
    assert Payment.objects.get().status == Payment.Status.CANCELED


def test_prepaid_month_expires_through_grace(ws, pro, bdt_price) -> None:
    now = timezone.now()
    Subscription.objects.create(
        workspace=ws,
        plan=pro,
        price=bdt_price,
        provider="sslcommerz",
        status=Subscription.Status.ACTIVE,
        current_period_end=now - timedelta(hours=1),
    )
    services.sync_plan(ws)
    assert services.expire_subscriptions(now) == 1
    sub = Subscription.objects.get()
    assert sub.status == Subscription.Status.PAST_DUE
    assert plan_for(ws).code == "pro"  # still usable during grace
    assert services.expire_subscriptions(now + timedelta(days=4)) == 1
    assert Subscription.objects.get().status == Subscription.Status.CANCELED
    assert plan_for(ws).code == "free"


# --- Paddle ----------------------------------------------------------------------------------


TEST_SECRET = "pdl_ntfset_secret"


def sign(body: bytes, secret: str = TEST_SECRET, ts: int | None = None) -> str:
    ts = int(time.time()) if ts is None else ts
    h1 = hmac.new(secret.encode(), f"{ts}:".encode() + body, hashlib.sha256).hexdigest()
    return f"ts={ts};h1={h1}"


def paddle_event(ws, event_id="evt_1", kind="subscription.created", status="active") -> bytes:
    return json.dumps(
        {
            "event_id": event_id,
            "event_type": kind,
            "data": {
                "id": "sub_01",
                "status": status,
                "custom_data": {"workspace_id": str(ws.id)},
                "items": [{"price": {"id": "pri_01pro"}}],
                "current_billing_period": {"ends_at": "2027-01-10T00:00:00Z"},
            },
        }
    ).encode()


def post_paddle(body: bytes, signature: str):
    return APIClient().generic(
        "POST",
        "/api/billing/webhooks/paddle/",
        body,
        content_type="application/json",
        HTTP_PADDLE_SIGNATURE=signature,
    )


def test_paddle_checkout_creates_transaction(client, ws, usd_price, gateway) -> None:
    gateway["answers"]["/transactions"] = {
        "data": {"id": "txn_01", "checkout": {"url": "https://sandbox-checkout.paddle.test/txn_01"}}
    }
    res = checkout(client, ws, usd_price)
    assert res.status_code == 200, res.content
    req = gateway["requests"][0]
    assert req.headers["Authorization"] == "Bearer pdl_test_key"
    sent = json.loads(req.content)
    assert sent["items"] == [{"price_id": "pri_01pro", "quantity": 1}]
    assert sent["custom_data"]["workspace_id"] == str(ws.id)


def test_paddle_webhook_signed_and_idempotent(ws, usd_price) -> None:
    body = paddle_event(ws)
    assert post_paddle(body, sign(body)).status_code == 200
    sub = Subscription.objects.get(workspace=ws)
    assert sub.status == Subscription.Status.ACTIVE and sub.provider_subscription_id == "sub_01"
    assert plan_for(ws).code == "pro"
    # Same event again (replay): accepted but not applied twice.
    again = post_paddle(body, sign(body))
    assert again.content == b"duplicate"
    assert WebhookEvent.objects.count() == 1

    canceled = paddle_event(ws, event_id="evt_2", kind="subscription.canceled", status="canceled")
    post_paddle(canceled, sign(canceled))
    assert Subscription.objects.get().status == Subscription.Status.CANCELED
    assert plan_for(ws).code == "free"


@pytest.mark.parametrize(
    "make_sig",
    [
        lambda body: sign(body, secret="wrong"),
        lambda body: sign(body, ts=int(time.time()) - 3600),  # too old
        lambda body: "",
        lambda body: sign(b"other body"),
    ],
)
def test_paddle_webhook_rejects_bad_signatures(ws, usd_price, make_sig) -> None:
    body = paddle_event(ws)
    assert post_paddle(body, make_sig(body)).status_code == 401
    assert not Subscription.objects.exists()
    assert not WebhookEvent.objects.exists()


def test_paddle_signature_accepts_rotated_secret_list() -> None:
    body = b"{}"
    good = sign(body).split(";")[1]
    header = f"ts={int(time.time())};h1=deadbeef;{good}"
    assert paddle.verify_signature(header, body)


def test_paddle_event_for_unknown_price_is_ignored(ws, usd_price) -> None:
    body = json.loads(paddle_event(ws))
    body["data"]["items"][0]["price"]["id"] = "pri_unknown"
    raw = json.dumps(body).encode()
    assert post_paddle(raw, sign(raw)).status_code == 200
    assert not Subscription.objects.exists()
    assert WebhookEvent.objects.get().result == "ignored: unknown price"


# --- credit ledger ---------------------------------------------------------------------------


def test_credit_ledger_is_append_only_and_never_negative(ws) -> None:
    services.add_credits(workspace=ws, delta=100, reason="grant", reference="grant-1")
    services.add_credits(workspace=ws, delta=100, reason="grant", reference="grant-1")  # replay
    assert services.credit_balance(ws) == 100
    services.add_credits(workspace=ws, delta=-60, reason="use", reference="use-1")
    with pytest.raises(services.InsufficientCredits):
        services.add_credits(workspace=ws, delta=-50, reason="use", reference="use-2")
    assert services.credit_balance(ws) == 40

    entry = CreditEntry.objects.first()
    with pytest.raises(TypeError):
        entry.save()
    with pytest.raises(TypeError):
        entry.delete()
    with pytest.raises(TypeError):
        CreditEntry.objects.update(delta=0)
    with pytest.raises(TypeError):
        CreditEntry.objects.all().delete()


def test_db_refuses_negative_balance(ws) -> None:
    with pytest.raises(IntegrityError), transaction.atomic():
        CreditEntry.objects.create(
            workspace=ws, delta=-1, balance_after=-1, reason="x", reference="neg"
        )


def test_live_mode_is_refused() -> None:
    import os
    import subprocess
    import sys

    env = {**os.environ, "BILLING_MODE": "live", "DJANGO_SETTINGS_MODULE": "config.settings.test"}
    res = subprocess.run(
        [sys.executable, "-c", "import django; django.setup()"],
        env=env,
        capture_output=True,
        text=True,
        check=False,
    )
    assert res.returncode != 0
    assert "live is not allowed yet" in res.stderr
