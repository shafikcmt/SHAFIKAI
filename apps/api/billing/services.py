"""Subscription state machine. Effective plan = subscription plan while it grants access, else free."""

from __future__ import annotations

from datetime import datetime, timedelta

from django.conf import settings
from django.core.exceptions import ValidationError
from django.db import transaction
from django.utils import timezone

from audit.services import record
from channels.tasks import send_receipt_email
from workspaces.models import Workspace

from . import ledger
from .models import Payment, PaymentStatus, Plan, Subscription, SubStatus, WebhookEvent
from .providers.base import ParsedEvent

FREE = "free"


class BillingError(Exception):
    pass


def grants_access(sub: Subscription, now: datetime) -> bool:
    if sub.status == SubStatus.ACTIVE:
        return sub.current_period_end is None or now <= sub.current_period_end
    if sub.status == SubStatus.TRIAL:
        return sub.trial_ends_at is not None and now <= sub.trial_ends_at
    if sub.status == SubStatus.PAST_DUE:  # grace period: access continues briefly
        return sub.grace_ends_at is not None and now <= sub.grace_ends_at
    return False


def sync_plan(workspace: Workspace, now: datetime | None = None) -> str:
    """Set workspace.plan from its subscription. Returns the effective plan code."""
    now = now or timezone.now()
    sub = Subscription.objects.filter(workspace=workspace).select_related("plan").first()
    code = sub.plan_id if sub and grants_access(sub, now) else FREE
    if workspace.plan != code:
        workspace.plan = code
        workspace.save(update_fields=["plan", "updated_at"])
    return code


@transaction.atomic
def start_trial(workspace: Workspace, plan_code: str = "pro", now: datetime | None = None):
    now = now or timezone.now()
    if Subscription.objects.filter(workspace=workspace).exists():
        raise BillingError("A trial or subscription already exists for this workspace.")
    plan = Plan.objects.get(code=plan_code, is_active=True)
    sub = Subscription.objects.create(
        workspace=workspace,
        plan=plan,
        status=SubStatus.TRIAL,
        trial_ends_at=now + timedelta(days=settings.BILLING_TRIAL_DAYS),
    )
    sync_plan(workspace, now)
    return sub


@transaction.atomic
def cancel(workspace: Workspace, now: datetime | None = None) -> Subscription:
    """Cancel at period end: access continues until then, then the sweep downgrades to free."""
    now = now or timezone.now()
    sub = Subscription.objects.select_for_update().filter(workspace=workspace).first()
    if sub is None or sub.status == SubStatus.CANCELED:
        raise BillingError("There is no active subscription to cancel.")
    sub.cancel_at_period_end = True
    if sub.status == SubStatus.TRIAL:
        sub.status, sub.trial_ends_at = SubStatus.CANCELED, now
    sub.save()
    sync_plan(workspace, now)
    return sub


@transaction.atomic
def handle_event(event: ParsedEvent, provider: str, now: datetime | None = None) -> str:
    """Process a verified event exactly once. Returns "processed" or "duplicate"."""
    now = now or timezone.now()
    _, created = WebhookEvent.objects.get_or_create(
        provider=provider,
        event_id=event.event_id,
        defaults={"event_type": event.type, "payload": event.raw or {}},
    )
    if not created:
        return "duplicate"
    try:
        workspace = Workspace.objects.select_for_update().filter(pk=event.workspace_id).first()
    except (ValueError, ValidationError):
        workspace = None
    plan = Plan.objects.filter(code=event.plan_code).first()
    if workspace is None or plan is None:
        return "ignored"  # verified but refers to nothing we know; recorded for audit
    if event.type == "payment.succeeded" and (
        event.currency not in {"BDT", "USD"} or event.amount_minor < plan.price(event.currency)
    ):
        # A "paid" event for less than the plan costs (or in an unknown currency) never grants access.
        record("billing.event_rejected", workspace=workspace, provider=provider, reason="amount")
        return "ignored"
    sub = Subscription.objects.select_for_update().filter(workspace=workspace).first()

    if event.type == "payment.succeeded":
        payment, _ = Payment.objects.get_or_create(
            provider=provider,
            provider_payment_id=event.provider_payment_id,
            defaults={
                "workspace": workspace,
                "plan": plan,
                "amount_minor": event.amount_minor,
                "currency": event.currency,
                "status": PaymentStatus.SUCCEEDED,
            },
        )
        transaction.on_commit(lambda: send_receipt_email.delay(str(payment.pk)))
        base = max(now, sub.current_period_end) if sub and sub.current_period_end else now
        fields = {
            "plan": plan,
            "status": SubStatus.ACTIVE,
            "provider": provider,
            "provider_ref": event.provider_ref,
            "currency": event.currency,
            "current_period_end": base + timedelta(days=settings.BILLING_PERIOD_DAYS),
            "grace_ends_at": None,
            "cancel_at_period_end": False,
            "trial_ends_at": None,
        }
        if sub is None:
            sub = Subscription.objects.create(workspace=workspace, **fields)
        else:
            for k, v in fields.items():
                setattr(sub, k, v)
            sub.save()
        if plan.monthly_credits:
            ledger.apply(
                workspace,
                plan.monthly_credits,
                "plan_credits",
                f"{provider}:{event.event_id}:credits",
            )
    elif event.type == "payment.failed" and sub is not None and sub.status != SubStatus.CANCELED:
        Payment.objects.get_or_create(
            provider=provider,
            provider_payment_id=event.provider_payment_id,
            defaults={
                "workspace": workspace,
                "plan": plan,
                "amount_minor": event.amount_minor,
                "currency": event.currency,
                "status": PaymentStatus.FAILED,
            },
        )
        if sub.status in {SubStatus.ACTIVE, SubStatus.TRIAL}:
            sub.status = SubStatus.PAST_DUE
            sub.grace_ends_at = now + timedelta(days=settings.BILLING_GRACE_DAYS)
            sub.save()
    elif event.type == "subscription.canceled" and sub is not None:
        sub.cancel_at_period_end = True
        sub.save(update_fields=["cancel_at_period_end", "updated_at"])
    sync_plan(workspace, now)
    record("billing.event", workspace=workspace, provider=provider, type=event.type)
    return "processed"


def sweep(now: datetime | None = None) -> int:
    """Daily job: expire trials, end grace periods, finish period-end cancellations."""
    now = now or timezone.now()
    changed = 0
    for sub in Subscription.objects.select_related("workspace").exclude(status=SubStatus.CANCELED):
        new_status = None
        if sub.status == SubStatus.TRIAL and not grants_access(sub, now):
            new_status = SubStatus.CANCELED
        elif sub.status == SubStatus.PAST_DUE and not grants_access(sub, now):
            new_status = SubStatus.CANCELED
        elif (
            sub.status == SubStatus.ACTIVE
            and sub.current_period_end
            and now > sub.current_period_end
        ):
            # Period ended: cancelled-at-period-end ends; otherwise the renewal payment is overdue.
            if sub.cancel_at_period_end:
                new_status = SubStatus.CANCELED
            else:
                sub.status = SubStatus.PAST_DUE
                sub.grace_ends_at = now + timedelta(days=settings.BILLING_GRACE_DAYS)
                sub.save()
                changed += 1
        if new_status:
            sub.status = new_status
            sub.save()
            changed += 1
        sync_plan(sub.workspace, now)
    return changed
