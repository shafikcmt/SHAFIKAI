"""Billing workflows: checkout, confirming payments, subscription state and the credit ledger."""

import secrets
from datetime import datetime, timedelta

from django.conf import settings
from django.db import IntegrityError, transaction
from django.db.models import Sum
from django.utils import timezone
from django.utils.dateparse import parse_datetime

from audit.services import record
from usage.models import Plan, WorkspacePlan
from workspaces.models import Workspace

from .models import CreditEntry, Payment, PlanPrice, Provider, Subscription, WebhookEvent
from .providers import BillingError, Checkout, provider_for

MONTH = timedelta(days=30)


# --- plan state ------------------------------------------------------------------------------


def sync_plan(workspace: Workspace) -> None:
    """Point the workspace at its subscription's plan while it is usable, else the default."""
    sub = Subscription.objects.filter(workspace=workspace).select_related("plan").first()
    usable = sub is not None and sub.status in {
        Subscription.Status.TRIAL,
        Subscription.Status.ACTIVE,
        Subscription.Status.PAST_DUE,
    }
    if usable:
        WorkspacePlan.objects.update_or_create(workspace=workspace, defaults={"plan": sub.plan})
    else:
        WorkspacePlan.objects.filter(workspace=workspace).delete()


def _set_subscription(workspace_id, **fields) -> Subscription:
    sub, _ = Subscription.objects.update_or_create(workspace_id=workspace_id, defaults=fields)
    sync_plan(sub.workspace)
    return sub


def expire_subscriptions(now: datetime | None = None) -> int:
    """Prepaid (SSLCOMMERZ) months: active → past_due (grace) → canceled. Paddle drives its own."""
    now = now or timezone.now()
    grace = timedelta(days=settings.BILLING_GRACE_DAYS)
    changed = 0
    ending = Subscription.objects.filter(
        provider=Provider.SSLCOMMERZ,
        status=Subscription.Status.ACTIVE,
        current_period_end__lt=now,
    )
    for sub in ending:
        sub.status = Subscription.Status.PAST_DUE
        sub.grace_until = sub.current_period_end + grace
        sub.save(update_fields=["status", "grace_until", "updated_at"])
        changed += 1
    for sub in Subscription.objects.filter(
        provider=Provider.SSLCOMMERZ, status=Subscription.Status.PAST_DUE, grace_until__lt=now
    ).select_related("workspace"):
        sub.status = Subscription.Status.CANCELED
        sub.save(update_fields=["status", "updated_at"])
        sync_plan(sub.workspace)
        record("billing.subscription.expired", workspace=sub.workspace)
        changed += 1
    return changed


# --- checkout --------------------------------------------------------------------------------


def start_checkout(*, workspace: Workspace, user, price: PlanPrice) -> tuple[Payment, Checkout]:
    payment = Payment.objects.create(
        workspace=workspace,
        user=user,
        price=price,
        provider=price.provider,
        tran_id=f"sa_{secrets.token_hex(12)}",
        amount_minor=price.amount_minor,
        currency=price.currency,
    )
    try:
        checkout = provider_for(price.provider).start_checkout(
            payment=payment,
            user=user,
            plan_name=price.plan.name,
            callback_base=settings.BILLING_CALLBACK_BASE_URL.rstrip("/"),
        )
    except BillingError:
        payment.status = Payment.Status.FAILED
        payment.save(update_fields=["status", "updated_at"])
        raise
    payment.provider_ref = checkout.provider_ref[:128]
    payment.save(update_fields=["provider_ref", "updated_at"])
    record(
        "billing.checkout.started",
        actor=user,
        workspace=workspace,
        payment=str(payment.pk),
        provider=price.provider,
    )
    return payment, checkout


# --- SSLCOMMERZ ------------------------------------------------------------------------------


def confirm_sslcommerz(*, tran_id: str, val_id: str) -> Payment | None:
    """Confirm a payment with the validation API. Safe to call many times (IPN + redirect)."""
    payment = Payment.objects.filter(tran_id=tran_id, provider=Provider.SSLCOMMERZ).first()
    if payment is None or not val_id:
        return None
    if payment.status == Payment.Status.PAID:
        return payment
    gateway = provider_for(Provider.SSLCOMMERZ)
    answer = gateway.validate(val_id)
    with transaction.atomic():
        locked = (
            Payment.objects.select_for_update().select_related("price__plan").get(pk=payment.pk)
        )
        if locked.status == Payment.Status.PAID:
            return locked
        if not gateway.matches(answer, locked):
            locked.status = Payment.Status.FAILED
            locked.save(update_fields=["status", "updated_at"])
            record("billing.payment.rejected", workspace=locked.workspace, payment=str(locked.pk))
            return locked
        now = timezone.now()
        locked.status = Payment.Status.PAID
        locked.paid_at = now
        locked.provider_ref = str(answer.get("bank_tran_id") or val_id)[:128]
        locked.save(update_fields=["status", "paid_at", "provider_ref", "updated_at"])
        sub = Subscription.objects.select_for_update().filter(workspace=locked.workspace).first()
        same_plan = sub is not None and sub.plan_id == locked.price.plan_id
        still_running = sub and sub.current_period_end and sub.current_period_end > now
        start = sub.current_period_end if (same_plan and still_running) else now
        _set_subscription(
            locked.workspace_id,
            plan=locked.price.plan,
            price=locked.price,
            provider=Provider.SSLCOMMERZ,
            provider_subscription_id="",
            status=Subscription.Status.ACTIVE,
            current_period_end=start + MONTH,
            grace_until=None,
            cancel_at_period_end=True,  # prepaid: it ends unless paid again
        )
    record("billing.payment.paid", workspace=locked.workspace, payment=str(locked.pk))
    return locked


def mark_sslcommerz_unpaid(tran_id: str, status: str) -> None:
    Payment.objects.filter(
        tran_id=tran_id, provider=Provider.SSLCOMMERZ, status=Payment.Status.PENDING
    ).update(
        status=Payment.Status.CANCELED if status == "CANCELLED" else Payment.Status.FAILED,
        updated_at=timezone.now(),
    )


# --- Paddle ----------------------------------------------------------------------------------

PADDLE_STATUS = {
    "trialing": Subscription.Status.TRIAL,
    "active": Subscription.Status.ACTIVE,
    "past_due": Subscription.Status.PAST_DUE,
    "paused": Subscription.Status.CANCELED,
    "canceled": Subscription.Status.CANCELED,
}


def record_event(provider: str, event_id: str, event_type: str) -> WebhookEvent | None:
    """Store the event id once. Returns None for a replay (already seen)."""
    try:
        with transaction.atomic():
            return WebhookEvent.objects.create(
                provider=provider, event_id=event_id[:128], event_type=event_type[:64]
            )
    except IntegrityError:
        return None


def handle_paddle_event(event: dict) -> str:
    """Apply one verified Paddle event. Returns a short result for the webhook log."""
    kind = str(event.get("event_type", ""))
    data = event.get("data") or {}
    custom = data.get("custom_data") or {}
    workspace = Workspace.objects.filter(pk=custom.get("workspace_id")).first()
    if workspace is None:
        return "ignored: no workspace"

    if kind == "transaction.completed":
        tran_id = str(custom.get("tran_id", ""))
        updated = (
            Payment.objects.filter(tran_id=tran_id, workspace=workspace, provider=Provider.PADDLE)
            .exclude(status=Payment.Status.PAID)
            .update(status=Payment.Status.PAID, paid_at=timezone.now(), updated_at=timezone.now())
        )
        return f"payment paid ({updated})"

    if kind.startswith("subscription."):
        items = data.get("items") or []
        price_id = ((items[0] if items else {}).get("price") or {}).get("id", "")
        price = (
            PlanPrice.objects.filter(provider=Provider.PADDLE, provider_price_id=price_id)
            .select_related("plan")
            .first()
        )
        if price is None:
            return "ignored: unknown price"
        status = PADDLE_STATUS.get(str(data.get("status", "")), Subscription.Status.CANCELED)
        period = data.get("current_billing_period") or {}
        ends = parse_datetime(period["ends_at"]) if period.get("ends_at") else None
        scheduled = data.get("scheduled_change") or {}
        with transaction.atomic():
            _set_subscription(
                workspace.pk,
                plan=price.plan,
                price=price,
                provider=Provider.PADDLE,
                provider_subscription_id=str(data.get("id", ""))[:64],
                status=status,
                current_period_end=ends,
                grace_until=None,
                cancel_at_period_end=scheduled.get("action") == "cancel",
            )
        record(f"billing.subscription.{status}", workspace=workspace, provider="paddle")
        return f"subscription {status}"
    return "ignored: event type"


# --- credit ledger ---------------------------------------------------------------------------


class InsufficientCredits(Exception):
    pass


def credit_balance(workspace: Workspace) -> int:
    total = CreditEntry.objects.for_workspace(workspace).aggregate(total=Sum("delta"))["total"]
    return total or 0


def add_credits(*, workspace: Workspace, delta: int, reason: str, reference: str) -> CreditEntry:
    """Append one ledger entry (positive or negative). Idempotent by `reference`.

    The workspace row is locked so concurrent entries see each other's balance; the database
    constraint still refuses a negative balance if anything slips through.
    """
    with transaction.atomic():
        Workspace.objects.select_for_update().get(pk=workspace.pk)
        existing = CreditEntry.objects.filter(reference=reference).first()
        if existing is not None:
            if existing.workspace_id != workspace.pk:
                raise ValueError("This reference belongs to another workspace.")
            return existing
        balance = credit_balance(workspace) + delta
        if balance < 0:
            raise InsufficientCredits("Not enough credits.")
        return CreditEntry.objects.create(
            workspace=workspace,
            delta=delta,
            balance_after=balance,
            reason=reason[:120],
            reference=reference[:128],
        )


def public_plans():
    """Plans for sale: public, with at least one active price, cheapest first."""
    return (
        Plan.objects.filter(is_public=True, prices__active=True)
        .distinct()
        .order_by("sort_order", "name")
        .prefetch_related("prices")
    )
