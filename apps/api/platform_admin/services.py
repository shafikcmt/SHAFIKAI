"""Platform overview for staff: users, plans, payments, usage and AI cost.

Reads only counts and money. It never touches chat messages, notes, memory, documents or
mail content, so staff can run the business without seeing what customers wrote.
"""

from datetime import timedelta

from django.contrib.auth import get_user_model
from django.db.models import Count, OuterRef, Q, Subquery, Sum
from django.db.models.functions import Coalesce
from django.utils import timezone

from billing.models import Payment, Subscription
from usage.models import UsageEvent
from workspaces.models import Membership, Role, Workspace

User = get_user_model()
WINDOW_DAYS = 30
MAX_ROWS = 200


def overview(*, query: str = "") -> dict:
    since = timezone.now() - timedelta(days=WINDOW_DAYS)
    events = UsageEvent.objects.filter(created_at__gte=since)
    totals = events.aggregate(
        calls=Count("id"),
        tokens=Coalesce(Sum("input_tokens"), 0) + Coalesce(Sum("output_tokens"), 0),
        cost=Coalesce(Sum("cost_micros"), 0),
        platform_cost=Coalesce(Sum("cost_micros", filter=Q(key_source="platform")), 0),
    )
    revenue = list(
        Payment.objects.filter(status=Payment.Status.PAID, paid_at__gte=since)
        .values("currency")
        .annotate(amount_minor=Sum("amount_minor"), count=Count("id"))
        .order_by("currency")
    )
    subscriptions = dict(
        Subscription.objects.values_list("status").annotate(n=Count("id")).order_by()
    )

    owned_plan = Subquery(
        Membership.objects.filter(user=OuterRef("pk"), role=Role.OWNER)
        .order_by("created_at")
        .values("workspace__plan_link__plan__name")[:1]
    )
    users = User.objects.all()
    if query.strip():
        users = users.filter(Q(email__icontains=query) | Q(first_name__icontains=query))
    rows = (
        users.annotate(
            workspaces=Count("memberships", distinct=True),
            paid_plan=owned_plan,
        )
        .order_by("-date_joined")
        .values("id", "email", "first_name", "date_joined", "workspaces", "paid_plan")[:MAX_ROWS]
    )
    ids = [r["id"] for r in rows]
    usage = {
        r["user_id"]: r
        for r in events.filter(user_id__in=ids)
        .values("user_id")
        .annotate(
            calls=Count("id"),
            tokens=Coalesce(Sum("input_tokens"), 0) + Coalesce(Sum("output_tokens"), 0),
            cost=Coalesce(Sum("cost_micros"), 0),
        )
    }
    paid = {
        (r["user_id"], r["currency"]): r["total"]
        for r in Payment.objects.filter(status=Payment.Status.PAID, user_id__in=ids)
        .values("user_id", "currency")
        .annotate(total=Sum("amount_minor"))
    }
    return {
        "window_days": WINDOW_DAYS,
        "totals": {
            "users": User.objects.count(),
            "workspaces": Workspace.objects.count(),
            "ai_calls": totals["calls"],
            "tokens": totals["tokens"],
            "ai_cost_micros": totals["cost"],
            "platform_ai_cost_micros": totals["platform_cost"],
            "subscriptions": subscriptions,
            "revenue": revenue,
        },
        "users": [
            {
                "id": str(r["id"]),
                "email": r["email"],
                "name": r["first_name"],
                "joined": r["date_joined"],
                "workspaces": r["workspaces"],
                "plan": r["paid_plan"] or "Free",
                "ai_calls": usage.get(r["id"], {}).get("calls", 0),
                "tokens": usage.get(r["id"], {}).get("tokens", 0),
                "ai_cost_micros": usage.get(r["id"], {}).get("cost", 0),
                "paid": {cur: total for (uid, cur), total in paid.items() if uid == r["id"]},
            }
            for r in rows
        ],
    }
