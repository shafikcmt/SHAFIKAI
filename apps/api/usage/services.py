from __future__ import annotations

from datetime import timedelta

from django.conf import settings
from django.db import transaction
from django.db.models import Count, Sum
from django.utils import timezone

from .models import KeySource, ReservationStatus, UsageEvent, UsageReservation

STALE_RESERVATION = timedelta(minutes=10)


class LimitExceeded(Exception):
    """Raised before an AI call when the workspace plan limit would be exceeded."""


def _limits(workspace) -> dict[str, int]:
    """DB plan entitlements (editable in admin); falls back to settings if the plan row is missing."""
    from billing.models import Plan

    plan = Plan.objects.filter(code=workspace.plan).first()
    if plan is not None:
        return {
            "daily_tokens": plan.daily_tokens,
            "monthly_tokens": plan.monthly_tokens,
            "daily_messages": plan.daily_messages,
        }
    return settings.PLAN_LIMITS[workspace.plan]


def _held(workspace) -> tuple[int, int]:
    """(tokens, messages) reserved by in-flight calls. In-flight calls count against BOTH limits,
    otherwise N parallel requests could all pass the message check before any is settled."""
    cutoff = timezone.now() - STALE_RESERVATION
    agg = UsageReservation.objects.filter(
        workspace=workspace, status=ReservationStatus.HELD, created_at__gte=cutoff
    ).aggregate(t=Sum("tokens"), n=Count("id"))
    return agg["t"] or 0, agg["n"]


def _spent(workspace, since) -> tuple[int, int]:
    """Platform-paid tokens and messages since `since`. BYOK costs the platform nothing."""
    agg = UsageEvent.objects.filter(
        workspace=workspace, key_source=KeySource.PLATFORM, created_at__gte=since
    ).aggregate(t_in=Sum("input_tokens"), t_out=Sum("output_tokens"), n=Count("id"))
    return (agg["t_in"] or 0) + (agg["t_out"] or 0), agg["n"]


def usage_summary(workspace) -> dict:
    now = timezone.now()
    day = now.replace(hour=0, minute=0, second=0, microsecond=0)
    month = day.replace(day=1)
    day_tokens, day_msgs = _spent(workspace, day)
    month_tokens, _ = _spent(workspace, month)
    lim = _limits(workspace)
    return {
        "plan": workspace.plan,
        "daily_tokens": {"used": day_tokens, "limit": lim["daily_tokens"]},
        "monthly_tokens": {"used": month_tokens, "limit": lim["monthly_tokens"]},
        "daily_messages": {"used": day_msgs, "limit": lim["daily_messages"]},
    }


@transaction.atomic
def reserve(workspace, estimated_tokens: int, key_source: str) -> UsageReservation | None:
    """Budget check BEFORE the call. BYOK calls skip platform limits (no reservation)."""
    if key_source == KeySource.BYOK:
        return None
    # Serialize concurrent reservations per workspace.
    type(workspace).objects.select_for_update().get(pk=workspace.pk)
    s = usage_summary(workspace)
    held, held_messages = _held(workspace)
    if s["daily_messages"]["used"] + held_messages + 1 > s["daily_messages"]["limit"]:
        raise LimitExceeded("Daily message limit reached. It resets at midnight UTC.")
    if s["daily_tokens"]["used"] + held + estimated_tokens > s["daily_tokens"]["limit"]:
        raise LimitExceeded("Daily token limit reached. Try again tomorrow or upgrade your plan.")
    if s["monthly_tokens"]["used"] + held + estimated_tokens > s["monthly_tokens"]["limit"]:
        raise LimitExceeded("Monthly token limit reached. Upgrade your plan or add your own key.")
    return UsageReservation.objects.create(workspace=workspace, tokens=estimated_tokens)


@transaction.atomic
def settle(
    reservation: UsageReservation | None,
    *,
    workspace,
    user,
    conversation_id,
    provider: str,
    model: str,
    key_source: str,
    input_tokens: int,
    output_tokens: int,
    status: str = "ok",
) -> UsageEvent:
    """Usage event AFTER the call (also for cancelled/errored calls); releases the hold."""
    if reservation is not None:
        reservation.status = ReservationStatus.SETTLED
        reservation.settled_at = timezone.now()
        reservation.save(update_fields=["status", "settled_at"])
    return UsageEvent.objects.create(
        workspace=workspace,
        user=user,
        conversation_id=conversation_id,
        provider=provider,
        model=model,
        key_source=key_source,
        input_tokens=input_tokens,
        output_tokens=output_tokens,
        status=status,
    )
