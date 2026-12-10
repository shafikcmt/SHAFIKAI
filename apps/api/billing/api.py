import json

from django.conf import settings
from django.db import transaction
from django.http import HttpResponse, HttpResponseRedirect
from django.views.decorators.csrf import csrf_exempt
from rest_framework import serializers
from rest_framework.decorators import api_view, authentication_classes, permission_classes
from rest_framework.exceptions import PermissionDenied
from rest_framework.permissions import AllowAny
from rest_framework.request import Request
from rest_framework.response import Response

from usage.models import Plan
from usage.services import plan_for
from workspaces.models import Role
from workspaces.permissions import require_membership

from . import services
from .models import Payment, PlanPrice, Provider, Subscription
from .providers import BillingError, paddle

BILLING_ROLES = {Role.OWNER, Role.ADMIN}


class PriceSerializer(serializers.ModelSerializer):
    class Meta:
        model = PlanPrice
        fields = ["id", "currency", "provider", "amount_minor"]


class PlanSerializer(serializers.ModelSerializer):
    prices = serializers.SerializerMethodField()

    class Meta:
        model = Plan
        fields = [
            "code",
            "name",
            "daily_token_limit",
            "monthly_token_limit",
            "max_skills",
            "max_documents",
            "max_mailboxes",
            "max_devices",
            "monthly_voice_minutes",
            "monthly_ai_drafts",
            "monthly_mail_summaries",
            "prices",
        ]

    def get_prices(self, plan: Plan) -> list:
        return PriceSerializer([p for p in plan.prices.all() if p.active], many=True).data


class SubscriptionSerializer(serializers.ModelSerializer):
    plan = serializers.CharField(source="plan.code")

    class Meta:
        model = Subscription
        fields = ["plan", "provider", "status", "current_period_end", "cancel_at_period_end"]


class PaymentSerializer(serializers.ModelSerializer):
    plan = serializers.CharField(source="price.plan.name")

    class Meta:
        model = Payment
        fields = ["id", "plan", "provider", "amount_minor", "currency", "status", "created_at"]


class CheckoutSerializer(serializers.Serializer):
    price_id = serializers.UUIDField()


@api_view(["GET"])
def billing_overview(request: Request, workspace_id) -> Response:
    membership = require_membership(request, workspace_id)
    workspace = membership.workspace
    plan = plan_for(workspace)
    can_manage = membership.role in BILLING_ROLES
    sub = Subscription.objects.filter(workspace=workspace).select_related("plan").first()
    payments = (
        Payment.objects.for_workspace(workspace).select_related("price__plan")[:20]
        if can_manage
        else []
    )
    return Response(
        {
            "mode": settings.BILLING_MODE,
            "can_manage": can_manage,
            "plan": PlanSerializer(plan).data if plan else None,
            "subscription": SubscriptionSerializer(sub).data if sub else None,
            "plans": PlanSerializer(services.public_plans(), many=True).data,
            "payments": PaymentSerializer(payments, many=True).data,
            "credits": services.credit_balance(workspace),
        }
    )


@api_view(["POST"])
def checkout(request: Request, workspace_id) -> Response:
    membership = require_membership(request, workspace_id)
    if membership.role not in BILLING_ROLES:
        raise PermissionDenied("Only the workspace owner or an admin can change the plan.")
    body = CheckoutSerializer(data=request.data)
    body.is_valid(raise_exception=True)
    price = (
        PlanPrice.objects.filter(
            pk=body.validated_data["price_id"], active=True, plan__is_public=True
        )
        .select_related("plan")
        .first()
    )
    if price is None:
        return Response({"detail": "This price is not available."}, status=404)
    try:
        _, result = services.start_checkout(
            workspace=membership.workspace, user=request.user, price=price
        )
    except BillingError as exc:
        return Response({"detail": str(exc), "code": "billing_unavailable"}, status=409)
    return Response({"url": result.url})


def _web(path: str) -> str:
    return f"{settings.WEB_ORIGIN.rstrip('/')}{path}"


@csrf_exempt
@api_view(["POST"])
@authentication_classes([])
@permission_classes([AllowAny])
def sslcommerz_ipn(request: Request) -> HttpResponse:
    """Server-to-server notice. We confirm with the validation API; the body is not trusted."""
    tran_id = str(request.data.get("tran_id", ""))[:64]
    status = str(request.data.get("status", ""))
    try:
        if status == "VALID":
            services.confirm_sslcommerz(tran_id=tran_id, val_id=str(request.data.get("val_id", "")))
        elif status in {"FAILED", "CANCELLED", "EXPIRED"}:
            services.mark_sslcommerz_unpaid(tran_id, status)
    except BillingError:
        return HttpResponse(status=502)  # the gateway retries the IPN
    return HttpResponse("ok")


@csrf_exempt
@api_view(["POST"])
@authentication_classes([])
@permission_classes([AllowAny])
def sslcommerz_return(request: Request) -> HttpResponse:
    """The browser comes back here from the gateway. Same checks as the IPN, then redirect."""
    tran_id = str(request.data.get("tran_id", ""))[:64]
    status = str(request.data.get("status", ""))
    outcome = "failed"
    try:
        if status == "VALID":
            payment = services.confirm_sslcommerz(
                tran_id=tran_id, val_id=str(request.data.get("val_id", ""))
            )
            if payment is not None and payment.status == Payment.Status.PAID:
                outcome = "success"
        else:
            services.mark_sslcommerz_unpaid(tran_id, status)
            outcome = "canceled" if status == "CANCELLED" else "failed"
    except BillingError:
        outcome = "pending"
    return HttpResponseRedirect(_web(f"/app/billing?payment={outcome}"), status=303)


@csrf_exempt
@api_view(["POST"])
@authentication_classes([])
@permission_classes([AllowAny])
def paddle_webhook(request: Request) -> HttpResponse:
    raw = request.body
    if not paddle.verify_signature(request.headers.get("Paddle-Signature", ""), raw):
        return HttpResponse(status=401)
    try:
        event = json.loads(raw)
    except ValueError:
        return HttpResponse(status=400)
    event_id = str(event.get("event_id", ""))
    if not event_id:
        return HttpResponse(status=400)
    # One transaction: if handling fails, the event id is not kept and Paddle's retry runs again.
    with transaction.atomic():
        logged = services.record_event(Provider.PADDLE, event_id, str(event.get("event_type", "")))
        if logged is None:
            return HttpResponse("duplicate")
        logged.result = services.handle_paddle_event(event)[:200]
        logged.save(update_fields=["result"])
    return HttpResponse("ok")
