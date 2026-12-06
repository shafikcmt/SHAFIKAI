import hashlib
import hmac
import json
import subprocess
import sys
import time
from datetime import timedelta
from urllib.parse import urlencode

import pytest
from django.db import IntegrityError, transaction
from django.test import override_settings
from django.utils import timezone
from rest_framework.test import APIClient

from billing import ledger, services
from billing.models import (
    CreditAccount,
    CreditLedgerEntry,
    Payment,
    Plan,
    Subscription,
    WebhookEvent,
)
from billing.providers import sslcommerz
from billing.providers.mock import sign
from usage.services import usage_summary
from workspaces.models import Membership, Workspace

pytestmark = pytest.mark.django_db


@pytest.fixture
def ws(alice, api):
    api.force_authenticate(alice)
    return Workspace.objects.for_user(alice).get()


def mock_event(
    ws, kind="payment.succeeded", plan="pro", event_id=None, payment_id="pay_1", ts=None
):
    payload = {
        "event_id": event_id or f"evt_{time.time_ns()}",
        "type": kind,
        "workspace_id": str(ws.id),
        "plan": plan,
        "payment_id": payment_id,
        "amount_minor": 1499,
        "currency": "USD",
    }
    body = json.dumps(payload).encode()
    ts = int(time.time()) if ts is None else ts
    return payload, body, {"X-Mock-Timestamp": str(ts), "X-Mock-Signature": sign(body, ts)}


def post_webhook(client, body, headers, provider="mock"):
    h = {f"HTTP_{k.upper().replace('-', '_')}": v for k, v in headers.items()}
    return client.post(
        f"/api/billing/webhooks/{provider}/", data=body, content_type="application/json", **h
    )


# ---------- plans & entitlements ----------
def test_plans_public_with_integer_minor_units(client):
    data = client.get("/api/billing/plans/").json()
    assert [p["code"] for p in data] == ["free", "starter", "pro"]
    assert all(
        isinstance(p["prices"]["BDT"], int) and isinstance(p["prices"]["USD"], int) for p in data
    )
    assert data[0]["prices"] == {"BDT": 0, "USD": 0}


def test_limits_follow_db_plan_and_upgrade(api, ws):
    assert usage_summary(ws)["daily_messages"]["limit"] == 30
    Plan.objects.filter(code="free").update(daily_messages=7)  # admin edit takes effect
    assert usage_summary(ws)["daily_messages"]["limit"] == 7
    services.start_trial(ws)
    ws.refresh_from_db()
    assert ws.plan == "pro" and usage_summary(ws)["daily_messages"]["limit"] == 1000


# ---------- webhooks: signature, replay, idempotency ----------
def test_webhook_rejects_bad_signature_and_stale_timestamp(ws):
    client = APIClient(enforce_csrf_checks=True)  # webhooks are CSRF-exempt, signature-verified
    _, body, headers = mock_event(ws)
    assert post_webhook(client, body, {**headers, "X-Mock-Signature": "0" * 64}).status_code == 400
    _, body2, stale = mock_event(ws, ts=int(time.time()) - 3600)
    assert post_webhook(client, body2, stale).status_code == 400
    assert post_webhook(client, body, {}).status_code == 400
    assert Subscription.objects.count() == 0 and WebhookEvent.objects.count() == 0


def test_payment_activates_plan_credits_and_is_idempotent(ws):
    client = APIClient(enforce_csrf_checks=True)
    _, body, headers = mock_event(ws, event_id="evt_same")
    r = post_webhook(client, body, headers)
    assert r.status_code == 200 and r.json() == {"status": "processed"}
    ws.refresh_from_db()
    sub = Subscription.objects.get()
    assert (sub.status, sub.plan_id, ws.plan) == ("active", "pro", "pro")
    assert sub.current_period_end > timezone.now() + timedelta(days=29)
    pay = Payment.objects.get()
    assert (pay.amount_minor, pay.currency, pay.status) == (1499, "USD", "succeeded")
    assert ledger.balance(ws) == 2000

    # replay of the SAME signed request: no double payment, no double credits
    r2 = post_webhook(client, body, headers)
    assert r2.json() == {"status": "duplicate"}
    assert Payment.objects.count() == 1 and ledger.balance(ws) == 2000
    assert WebhookEvent.objects.count() == 1


def test_renewal_extends_period_from_current_end(ws):
    client = APIClient()
    _, b1, h1 = mock_event(ws, payment_id="pay_a")
    post_webhook(client, b1, h1)
    first_end = Subscription.objects.get().current_period_end
    _, b2, h2 = mock_event(ws, payment_id="pay_b")
    post_webhook(client, b2, h2)
    assert Subscription.objects.get().current_period_end >= first_end + timedelta(days=29)
    assert ledger.balance(ws) == 4000


def test_unknown_workspace_is_recorded_but_changes_nothing(ws):
    payload = {
        "event_id": "evt_x",
        "type": "payment.succeeded",
        "plan": "pro",
        "workspace_id": "00000000-0000-0000-0000-000000000000",
        "payment_id": "p",
    }
    body = json.dumps(payload).encode()
    ts = int(time.time())
    r = post_webhook(
        APIClient(), body, {"X-Mock-Timestamp": str(ts), "X-Mock-Signature": sign(body, ts)}
    )
    assert r.json() == {"status": "ignored"} and Payment.objects.count() == 0


def test_webhook_404_when_billing_disabled(ws):
    _, body, headers = mock_event(ws)
    with override_settings(BILLING_MODE="disabled"):
        assert post_webhook(APIClient(), body, headers).status_code == 404


# ---------- subscription states ----------
def test_trial_lifecycle(ws):
    sub = services.start_trial(ws)
    assert sub.status == "trial" and ws.plan == "pro"
    with pytest.raises(services.BillingError):
        services.start_trial(ws)  # one trial per workspace
    services.sweep(timezone.now() + timedelta(days=3))
    sub.refresh_from_db()
    assert sub.status == "trial"
    assert services.sweep(timezone.now() + timedelta(days=8)) == 1
    sub.refresh_from_db()
    ws.refresh_from_db()
    assert sub.status == "canceled" and ws.plan == "free"


def test_past_due_keeps_access_during_grace_then_downgrades(ws):
    client = APIClient()
    post_webhook(client, *mock_event(ws, payment_id="p1")[1:])
    _, body, headers = mock_event(ws, kind="payment.failed", payment_id="p2")
    post_webhook(client, body, headers)
    sub = Subscription.objects.get()
    ws.refresh_from_db()
    assert sub.status == "past_due" and ws.plan == "pro"  # grace: still pro
    assert Payment.objects.filter(status="failed").count() == 1
    services.sweep(timezone.now() + timedelta(days=2))
    ws.refresh_from_db()
    assert ws.plan == "pro"
    services.sweep(timezone.now() + timedelta(days=4))
    sub.refresh_from_db()
    ws.refresh_from_db()
    assert sub.status == "canceled" and ws.plan == "free"


def test_recovery_payment_returns_to_active(ws):
    client = APIClient()
    post_webhook(client, *mock_event(ws, payment_id="p1")[1:])
    post_webhook(client, *mock_event(ws, kind="payment.failed", payment_id="p2")[1:])
    post_webhook(client, *mock_event(ws, payment_id="p3")[1:])
    sub = Subscription.objects.get()
    assert sub.status == "active" and sub.grace_ends_at is None


def test_cancel_keeps_access_until_period_end(api, ws):
    post_webhook(APIClient(), *mock_event(ws)[1:])
    r = api.post(f"/api/workspaces/{ws.id}/billing/cancel/")
    assert r.status_code == 200 and r.json()["cancel_at_period_end"] is True
    ws.refresh_from_db()
    assert ws.plan == "pro"
    services.sweep(timezone.now() + timedelta(days=31))
    sub = Subscription.objects.get()
    ws.refresh_from_db()
    assert sub.status == "canceled" and ws.plan == "free"
    assert api.post(f"/api/workspaces/{ws.id}/billing/cancel/").status_code == 409


def test_unpaid_renewal_goes_past_due_then_canceled(ws):
    post_webhook(APIClient(), *mock_event(ws)[1:])
    services.sweep(timezone.now() + timedelta(days=31))
    assert Subscription.objects.get().status == "past_due"
    services.sweep(timezone.now() + timedelta(days=36))
    assert Subscription.objects.get().status == "canceled"


# ---------- credit ledger ----------
def test_ledger_grant_spend_and_idempotency(ws):
    ledger.apply(ws, 100, "grant", "k1")
    ledger.apply(ws, 100, "grant", "k1")  # same key: no-op
    assert ledger.balance(ws) == 100
    ledger.apply(ws, -30, "spend", "k2")
    assert ledger.balance(ws) == 70
    assert [e.balance_after for e in CreditLedgerEntry.objects.order_by("created_at")] == [100, 70]


def test_balance_never_negative(ws):
    ledger.apply(ws, 10, "grant", "k1")
    with pytest.raises(ledger.InsufficientCredits):
        ledger.apply(ws, -11, "spend", "k2")
    assert ledger.balance(ws) == 10 and CreditLedgerEntry.objects.count() == 1


def test_db_constraint_blocks_negative_balance_even_bypassing_the_service(ws):
    ledger.apply(ws, 5, "grant", "k1")
    with pytest.raises(IntegrityError), transaction.atomic():
        CreditAccount.objects.filter(workspace=ws).update(balance=-1)


def test_ledger_entries_are_append_only(ws):
    entry = ledger.apply(ws, 5, "grant", "k1")
    entry.reason = "tampered"
    with pytest.raises(RuntimeError):
        entry.save()
    with pytest.raises(RuntimeError):
        entry.delete()


# ---------- checkout / roles / tenancy ----------
def test_checkout_via_mock_provider_and_roles(api, ws, bob):
    base = f"/api/workspaces/{ws.id}/billing/"
    r = api.post(base + "checkout/", {"plan": "pro", "currency": "USD"})
    assert r.status_code == 200 and r.json()["provider"] == "mock"
    assert "/dashboard/billing/checkout" in r.json()["checkout_url"]
    assert api.post(base + "checkout/", {"plan": "free", "currency": "USD"}).status_code == 400
    assert api.post(base + "checkout/", {"plan": "nope", "currency": "USD"}).status_code == 400
    Membership.objects.create(workspace=ws, user=bob, role="member")
    api.force_authenticate(bob)
    assert api.get(base).status_code == 200
    assert api.post(base + "checkout/", {"plan": "pro", "currency": "USD"}).status_code == 403
    assert api.post(base + "cancel/").status_code == 403


def test_checkout_503_when_billing_disabled(api, ws):
    with override_settings(BILLING_MODE="disabled"):
        r = api.post(
            f"/api/workspaces/{ws.id}/billing/checkout/", {"plan": "pro", "currency": "USD"}
        )
    assert r.status_code == 503


def test_cross_workspace_billing_endpoints_404(api, alice, bob):
    bob_ws = Workspace.objects.for_user(bob).get()
    api.force_authenticate(alice)
    base = f"/api/workspaces/{bob_ws.id}/billing/"
    assert api.get(base).status_code == 404
    for path in ("checkout/", "trial/", "cancel/", "dev-simulate/"):
        assert api.post(base + path, {"plan": "pro", "currency": "USD"}).status_code == 404


def test_dev_simulate_goes_through_real_signature_path(api, ws):
    base = f"/api/workspaces/{ws.id}/billing/"
    with override_settings(DEBUG=True):
        r = api.post(base + "dev-simulate/", {"plan": "pro", "currency": "USD"})
    assert r.json() == {"status": "processed"}
    ws.refresh_from_db()
    assert ws.plan == "pro" and api.get(base).json()["credit_balance"] == 2000
    with override_settings(DEBUG=False):
        assert api.post(base + "dev-simulate/", {"plan": "pro"}).status_code == 404


def test_billing_summary(api, ws):
    data = api.get(f"/api/workspaces/{ws.id}/billing/").json()
    assert data["effective_plan"] == "free" and data["subscription"] is None
    assert data["credit_balance"] == 0 and data["billing_mode"] == "sandbox"


def test_live_billing_mode_is_refused():
    code = "import os; os.environ['BILLING_MODE']='live'; import config.settings.base"
    r = subprocess.run([sys.executable, "-c", code], capture_output=True, text=True)
    assert r.returncode != 0 and "owner's approval" in r.stderr


# ---------- provider adapters ----------
def paddle_event(ws, kind="transaction.completed", ts=None, secret="test-paddle-secret"):
    payload = {
        "event_id": f"evt_{time.time_ns()}",
        "event_type": kind,
        "data": {
            "id": "txn_1",
            "currency_code": "USD",
            "details": {"totals": {"total": "1499"}},
            "custom_data": {"workspace_id": str(ws.id), "plan": "pro"},
        },
    }
    body = json.dumps(payload).encode()
    ts = int(time.time()) if ts is None else ts
    h1 = hmac.new(secret.encode(), f"{ts}:".encode() + body, hashlib.sha256).hexdigest()
    return body, {"Paddle-Signature": f"ts={ts};h1={h1}"}


def test_paddle_webhook_verified_and_applied(ws):
    body, headers = paddle_event(ws)
    r = post_webhook(APIClient(), body, headers, provider="paddle")
    assert r.status_code == 200
    assert (
        Payment.objects.get().provider == "paddle" and Subscription.objects.get().plan_id == "pro"
    )


def test_paddle_rejects_wrong_secret_and_replay_window(ws):
    body, headers = paddle_event(ws, secret="wrong")
    assert post_webhook(APIClient(), body, headers, provider="paddle").status_code == 400
    body, headers = paddle_event(ws, ts=int(time.time()) - 4000)
    assert post_webhook(APIClient(), body, headers, provider="paddle").status_code == 400


def test_paddle_checkout_uses_price_id_and_custom_data(ws, monkeypatch):
    from billing.providers.paddle import PaddleProvider

    seen = {}

    def fake_post(url, **kw):
        seen.update(url=url, **kw)
        return {"data": {"id": "txn_9", "checkout": {"url": "https://pay.example/c"}}}

    monkeypatch.setattr("billing.http.post", fake_post)
    out = PaddleProvider().create_checkout(ws, Plan.objects.get(code="pro"), "USD", "https://app/x")
    assert out.url == "https://pay.example/c" and seen["json"]["items"][0]["price_id"] == "pri_pro"
    assert seen["json"]["custom_data"] == {"workspace_id": str(ws.id), "plan": "pro"}
    assert "sandbox-api.paddle.com" in seen["url"]


def ssl_ipn(ws, status="VALID", amount="499.00", tamper=False):
    fields = {
        "tran_id": "tran_1",
        "val_id": "val_1",
        "amount": amount,
        "currency": "BDT",
        "status": status,
        "value_a": str(ws.id),
        "value_b": "starter",
        "verify_key": "tran_id,val_id,amount,currency,status,value_a,value_b",
    }
    fields["verify_sign"] = sslcommerz.compute_verify_sign(fields, "teststore@ssl")
    if tamper:
        fields["amount"] = "1.00"
    return urlencode(fields).encode()


def test_sslcommerz_ipn_valid_flow(ws, monkeypatch):
    monkeypatch.setattr(
        sslcommerz, "validate_with_gateway", lambda val_id: {"status": "VALID", "tran_id": "tran_1"}
    )
    r = APIClient().post(
        "/api/billing/webhooks/sslcommerz/",
        ssl_ipn(ws),
        content_type="application/x-www-form-urlencoded",
    )
    assert r.status_code == 200, r.content
    pay = Payment.objects.get()
    assert (pay.provider, pay.amount_minor, pay.currency) == ("sslcommerz", 49900, "BDT")
    assert Subscription.objects.get().plan_id == "starter"


def test_sslcommerz_rejects_tampered_and_gateway_mismatch(ws, monkeypatch):
    ct = "application/x-www-form-urlencoded"
    r = APIClient().post(
        "/api/billing/webhooks/sslcommerz/", ssl_ipn(ws, tamper=True), content_type=ct
    )
    assert r.status_code == 400
    monkeypatch.setattr(
        sslcommerz, "validate_with_gateway", lambda v: {"status": "INVALID_TRANSACTION"}
    )
    r = APIClient().post("/api/billing/webhooks/sslcommerz/", ssl_ipn(ws), content_type=ct)
    assert r.status_code == 400 and Payment.objects.count() == 0


def test_sslcommerz_failed_ipn_marks_past_due(ws):
    services.start_trial(ws)
    ct = "application/x-www-form-urlencoded"
    r = APIClient().post(
        "/api/billing/webhooks/sslcommerz/", ssl_ipn(ws, status="FAILED"), content_type=ct
    )
    assert r.status_code == 200 and Subscription.objects.get().status == "past_due"


def test_sslcommerz_checkout_posts_session(ws, monkeypatch):
    seen = {}

    def fake_post(url, **kw):
        seen.update(url=url, **kw)
        return {"status": "SUCCESS", "GatewayPageURL": "https://sandbox.sslcommerz.com/pay/abc"}

    monkeypatch.setattr("billing.http.post", fake_post)
    out = sslcommerz.SslcommerzProvider().create_checkout(
        ws, Plan.objects.get(code="starter"), "BDT", "https://app/x"
    )
    assert out.url.endswith("/pay/abc") and seen["data"]["total_amount"] == "499.00"
    assert seen["data"]["value_a"] == str(ws.id) and "sandbox.sslcommerz.com" in seen["url"]
