from django.conf import settings
from django.utils import timezone
from rest_framework import serializers
from rest_framework.decorators import api_view, authentication_classes, permission_classes
from rest_framework.permissions import AllowAny
from rest_framework.response import Response
from rest_framework.views import APIView

from audit.services import record
from workspaces.access import get_workspace

from . import ledger, services
from .models import Payment, Plan, Subscription
from .providers import BillingDisabled, get_provider, provider_for_currency
from .providers.base import WebhookError


def plan_data(p: Plan) -> dict:
    return {
        "code": p.code,
        "name": p.name,
        "prices": {"BDT": p.price_bdt_minor, "USD": p.price_usd_minor},
        "entitlements": {
            "daily_tokens": p.daily_tokens,
            "monthly_tokens": p.monthly_tokens,
            "daily_messages": p.daily_messages,
            "monthly_credits": p.monthly_credits,
        },
    }


@api_view(["GET"])
@authentication_classes([])
@permission_classes([AllowAny])
def plans(request):
    return Response([plan_data(p) for p in Plan.objects.filter(is_active=True)])


def _sub_data(sub: Subscription | None) -> dict | None:
    if sub is None:
        return None
    return {
        "plan": sub.plan_id,
        "status": sub.status,
        "provider": sub.provider,
        "currency": sub.currency,
        "trial_ends_at": sub.trial_ends_at,
        "current_period_end": sub.current_period_end,
        "grace_ends_at": sub.grace_ends_at,
        "cancel_at_period_end": sub.cancel_at_period_end,
    }


class BillingView(APIView):
    def get(self, request, ws):
        workspace = get_workspace(request, ws)
        sub = Subscription.objects.filter(workspace=workspace).select_related("plan").first()
        payments = Payment.objects.filter(workspace=workspace)[:10]
        return Response(
            {
                "billing_mode": settings.BILLING_MODE,
                "effective_plan": workspace.plan,
                "subscription": _sub_data(sub),
                "credit_balance": ledger.balance(workspace),
                "payments": [
                    {
                        "amount_minor": p.amount_minor,
                        "currency": p.currency,
                        "status": p.status,
                        "plan": p.plan_id,
                        "created_at": p.created_at,
                    }
                    for p in payments
                ],
            }
        )


class CheckoutIn(serializers.Serializer):
    plan = serializers.CharField()
    currency = serializers.ChoiceField(choices=["BDT", "USD"])


class CheckoutView(APIView):
    def post(self, request, ws):
        workspace = get_workspace(request, ws, admin=True)
        s = CheckoutIn(data=request.data)
        s.is_valid(raise_exception=True)
        plan = Plan.objects.filter(code=s.validated_data["plan"], is_active=True).first()
        currency = s.validated_data["currency"]
        if plan is None or plan.code == services.FREE or plan.price(currency) <= 0:
            return Response({"detail": "That plan cannot be purchased."}, status=400)
        try:
            provider = provider_for_currency(currency)
            checkout = provider.create_checkout(
                workspace, plan, currency, f"{settings.WEB_ORIGIN}/dashboard/billing/checkout"
            )
        except BillingDisabled as exc:
            return Response({"detail": str(exc)}, status=503)
        except Exception:
            return Response({"detail": "Could not start checkout. Please try again."}, status=502)
        record(
            "billing.checkout_started",
            request=request,
            actor=request.user,
            workspace=workspace,
            plan=plan.code,
            currency=currency,
            provider=provider.name,
        )
        return Response({"checkout_url": checkout.url, "provider": provider.name})


class TrialView(APIView):
    def post(self, request, ws):
        workspace = get_workspace(request, ws, admin=True)
        try:
            sub = services.start_trial(workspace)
        except services.BillingError as exc:
            return Response({"detail": str(exc)}, status=409)
        record("billing.trial_started", request=request, actor=request.user, workspace=workspace)
        return Response(_sub_data(sub), status=201)


class CancelView(APIView):
    def post(self, request, ws):
        workspace = get_workspace(request, ws, admin=True)
        try:
            sub = services.cancel(workspace)
        except services.BillingError as exc:
            return Response({"detail": str(exc)}, status=409)
        record("billing.canceled", request=request, actor=request.user, workspace=workspace)
        return Response(_sub_data(sub))


@api_view(["POST"])
@authentication_classes([])  # signature-verified instead of session/CSRF
@permission_classes([AllowAny])
def webhook(request, provider):
    try:
        impl = get_provider(provider)
    except BillingDisabled:
        return Response({"detail": "Not found"}, status=404)
    now = timezone.now()
    try:
        event = impl.parse_webhook(request.headers, request.body, now)
    except WebhookError as exc:
        return Response({"detail": str(exc)}, status=400)
    result = services.handle_event(event, provider, now)
    return Response({"status": result})
