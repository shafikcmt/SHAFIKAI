"""DEBUG-only: simulate the payment provider calling our webhook (sandbox e2e without a gateway)."""

import json
import time
import uuid

from django.conf import settings
from django.http import Http404
from django.utils import timezone
from rest_framework.response import Response
from rest_framework.views import APIView

from workspaces.access import get_workspace

from . import services
from .models import Plan
from .providers.mock import MockProvider, sign


class SimulatePaymentView(APIView):
    def post(self, request, ws):
        if not (settings.DEBUG and settings.BILLING_MOCK_PROVIDER):
            raise Http404
        workspace = get_workspace(request, ws, admin=True)
        plan = Plan.objects.get(code=request.data["plan"])
        currency = request.data.get("currency", "USD")
        ok = request.data.get("outcome", "success") == "success"
        payload = {
            "event_id": f"evt_{uuid.uuid4().hex}",
            "type": "payment.succeeded" if ok else "payment.failed",
            "workspace_id": str(workspace.id),
            "plan": plan.code,
            "payment_id": f"pay_{uuid.uuid4().hex[:12]}",
            "amount_minor": plan.price(currency),
            "currency": currency,
        }
        body = json.dumps(payload).encode()
        ts = int(time.time())
        # Go through the real parse + handle path so the signature check is exercised.
        event = MockProvider().parse_webhook(
            {"X-Mock-Timestamp": str(ts), "X-Mock-Signature": sign(body, ts)}, body, timezone.now()
        )
        return Response({"status": services.handle_event(event, "mock")})
