"""Plan limits, reservations and settlement. Called only by `ai_gateway.services`."""

from dataclasses import dataclass
from datetime import timedelta

from django.db import transaction
from django.db.models import F, Sum
from django.utils import timezone

from workspaces.models import Workspace

from .models import KeySource, Plan, UsageEvent, UsageReservation, WorkspacePlan

RESERVATION_TTL = timedelta(minutes=10)


class LimitExceeded(Exception):
    """The workspace has used its plan allowance. The message is safe to show."""

    def __init__(self, message: str, *, period: str) -> None:
        super().__init__(message)
        self.period = period


def plan_for(workspace: Workspace) -> Plan | None:
    link = WorkspacePlan.objects.select_related("plan").filter(workspace=workspace).first()
    if link:
        return link.plan
    return Plan.objects.filter(is_default=True).first()


def _period_starts(now=None):
    now = now or timezone.now()
    day = now.replace(hour=0, minute=0, second=0, microsecond=0)
    month = day.replace(day=1)
    return day, month


def _used_tokens(workspace: Workspace, since) -> int:
    total = (
        UsageEvent.objects.for_workspace(workspace)
        .filter(key_source=KeySource.PLATFORM, created_at__gte=since)
        .aggregate(t=Sum(F("input_tokens") + F("output_tokens")))["t"]
    )
    return int(total or 0)


def _held_tokens(workspace: Workspace) -> int:
    total = (
        UsageReservation.objects.for_workspace(workspace)
        .filter(
            key_source=KeySource.PLATFORM,
            status=UsageReservation.Status.OPEN,
            expires_at__gt=timezone.now(),
        )
        .aggregate(t=Sum("reserved_tokens"))["t"]
    )
    return int(total or 0)


@dataclass(frozen=True)
class UsageSummary:
    plan_code: str | None
    plan_name: str | None
    daily_limit: int
    monthly_limit: int
    used_today: int
    used_this_month: int


def summary(workspace: Workspace) -> UsageSummary:
    plan = plan_for(workspace)
    day, month = _period_starts()
    return UsageSummary(
        plan_code=plan.code if plan else None,
        plan_name=plan.name if plan else None,
        daily_limit=plan.daily_token_limit if plan else 0,
        monthly_limit=plan.monthly_token_limit if plan else 0,
        used_today=_used_tokens(workspace, day),
        used_this_month=_used_tokens(workspace, month),
    )


def reserve(
    *, workspace: Workspace, user, model_key: str, key_source: str, tokens: int
) -> UsageReservation:
    """Hold an allowance before the call. Platform-key calls are checked against the plan."""
    with transaction.atomic():
        # Lock the workspace row so two parallel requests cannot both pass the check.
        Workspace.objects.select_for_update().filter(pk=workspace.pk).first()
        if key_source == KeySource.PLATFORM:
            plan = plan_for(workspace)
            if plan is None:
                raise LimitExceeded("No plan is active for this workspace.", period="plan")
            day, month = _period_starts()
            held = _held_tokens(workspace)
            if _used_tokens(workspace, day) + held + tokens > plan.daily_token_limit:
                raise LimitExceeded(
                    "You have reached today's AI usage limit for your plan. "
                    "It resets at midnight (UTC), or you can upgrade your plan.",
                    period="daily",
                )
            if _used_tokens(workspace, month) + held + tokens > plan.monthly_token_limit:
                raise LimitExceeded(
                    "You have reached this month's AI usage limit for your plan. "
                    "Upgrade your plan or add your own API key.",
                    period="monthly",
                )
        return UsageReservation.objects.create(
            workspace=workspace,
            user=user,
            model_key=model_key,
            key_source=key_source,
            reserved_tokens=tokens,
            expires_at=timezone.now() + RESERVATION_TTL,
        )


def settle(
    reservation: UsageReservation,
    *,
    purpose: str,
    provider: str,
    provider_model: str,
    input_tokens: int,
    output_tokens: int,
    cost_micros: int,
    outcome: str,
) -> UsageEvent:
    """Record what the call actually used and close the reservation."""
    with transaction.atomic():
        UsageReservation.objects.filter(pk=reservation.pk).update(
            status=UsageReservation.Status.SETTLED
        )
        return UsageEvent.objects.create(
            workspace_id=reservation.workspace_id,
            user_id=reservation.user_id,
            reservation=reservation,
            purpose=purpose,
            provider=provider,
            model_key=reservation.model_key,
            provider_model=provider_model,
            key_source=reservation.key_source,
            input_tokens=input_tokens,
            output_tokens=output_tokens,
            cost_micros=cost_micros,
            outcome=outcome,
        )


def release(reservation: UsageReservation) -> None:
    """Give back a reservation whose call never ran (e.g. cancelled before it started)."""
    UsageReservation.objects.filter(pk=reservation.pk, status=UsageReservation.Status.OPEN).update(
        status=UsageReservation.Status.RELEASED
    )


class PlanLimitReached(Exception):
    """A count limit of the plan (skills, documents) is reached. The message is user-facing."""


def check_count_limit(workspace: Workspace, *, field: str, current: int, label: str) -> None:
    """Raise when adding one more item would pass the plan's limit.

    Call inside a transaction that locks the workspace row, so two uploads at once cannot both
    slip under the limit.
    """
    plan = plan_for(workspace)
    limit = getattr(plan, field, 0) if plan else 0
    if current >= limit:
        raise PlanLimitReached(
            f"Your plan allows {limit} {label}. Remove one or upgrade your plan to add more."
        )


def feature_used_this_month(workspace: Workspace, purpose: str) -> int:
    """Successful AI calls for one feature (e.g. `mail_draft`) this month, any key source."""
    _, month = _period_starts()
    return (
        UsageEvent.objects.for_workspace(workspace)
        .filter(purpose=purpose, outcome=UsageEvent.Outcome.OK, created_at__gte=month)
        .count()
    )


def check_monthly_feature(workspace: Workspace, *, field: str, purpose: str, label: str) -> None:
    """Raise PlanLimitReached when this month's allowance for a feature is used up."""
    plan = plan_for(workspace)
    limit = getattr(plan, field, 0) if plan else 0
    if feature_used_this_month(workspace, purpose) >= limit:
        raise PlanLimitReached(
            f"Your plan includes {limit} {label} a month and they are used up. "
            "They reset on the 1st, or you can upgrade your plan."
        )
