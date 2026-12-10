import pytest
from django.utils import timezone
from rest_framework.test import APIClient

from audit.models import AuditEvent
from billing.models import Payment, PlanPrice, Subscription
from conversations.models import Conversation, Message
from usage.models import Plan, UsageEvent, WorkspacePlan
from workspaces.models import Workspace

pytestmark = pytest.mark.django_db


@pytest.fixture
def staff(make_user):
    user = make_user(email="admin@example.com", name="Admin")
    user.is_staff = True
    user.save(update_fields=["is_staff"])
    return user


@pytest.fixture
def customer(make_user):
    return make_user(email="rahim@example.com", name="Rahim")


def test_non_staff_get_404(api, customer) -> None:
    api.force_authenticate(customer)
    assert api.get("/api/platform/overview/").status_code == 404
    assert APIClient().get("/api/platform/overview/").status_code in {401, 403}


def test_overview_counts_usage_cost_and_payments(api, staff, customer) -> None:
    ws = Workspace.objects.get(memberships__user=customer)
    pro = Plan.objects.create(code="pro", name="Pro", is_public=True)
    price = PlanPrice.objects.create(
        plan=pro, currency="BDT", provider="sslcommerz", amount_minor=99900
    )
    WorkspacePlan.objects.create(workspace=ws, plan=pro)
    Subscription.objects.create(workspace=ws, plan=pro, provider="sslcommerz", status="active")
    Payment.objects.create(
        workspace=ws,
        user=customer,
        price=price,
        provider="sslcommerz",
        tran_id="t1",
        amount_minor=99900,
        currency="BDT",
        status="paid",
        paid_at=timezone.now(),
    )
    for _ in range(2):
        UsageEvent.objects.create(
            workspace=ws,
            user=customer,
            provider="mock",
            model_key="m",
            provider_model="m",
            key_source="platform",
            input_tokens=10,
            output_tokens=5,
            cost_micros=1500,
        )
    convo = Conversation.objects.create(workspace=ws, user=customer, title="Private plan")
    Message.objects.create(
        workspace=ws, conversation=convo, role="user", content="secret margin 12%"
    )

    api.force_authenticate(staff)
    res = api.get("/api/platform/overview/")
    assert res.status_code == 200
    body = res.json()
    assert body["totals"]["ai_calls"] == 2
    assert body["totals"]["ai_cost_micros"] == 3000
    assert body["totals"]["subscriptions"] == {"active": 1}
    assert body["totals"]["revenue"] == [{"currency": "BDT", "amount_minor": 99900, "count": 1}]
    row = next(u for u in body["users"] if u["email"] == "rahim@example.com")
    assert row["plan"] == "Pro" and row["tokens"] == 30 and row["paid"] == {"BDT": 99900}
    # No customer content in the response.
    assert "secret margin" not in res.content.decode()
    assert "Private plan" not in res.content.decode()
    assert AuditEvent.objects.filter(action="platform_admin.overview.viewed").exists()


def test_overview_search(api, staff, customer) -> None:
    api.force_authenticate(staff)
    emails = [u["email"] for u in api.get("/api/platform/overview/?q=rahim").json()["users"]]
    assert emails == ["rahim@example.com"]
