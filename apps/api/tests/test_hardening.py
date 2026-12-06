import pytest
from django.test import RequestFactory, override_settings
from rest_framework.test import APIClient

from billing.models import Plan
from core.ip import client_ip
from tests.conftest import PASSWORD
from workspaces.models import Workspace

pytestmark = pytest.mark.django_db


def req(xff=None, remote="10.0.0.9"):
    meta = {"REMOTE_ADDR": remote}
    if xff:
        meta["HTTP_X_FORWARDED_FOR"] = xff
    return RequestFactory().get("/", **{k: v for k, v in meta.items()})


@pytest.mark.parametrize(
    "n,xff,expected",
    [
        (0, "1.2.3.4", "10.0.0.9"),  # no trusted proxy: header ignored
        (1, "evil, 5.6.7.8", "5.6.7.8"),  # client-supplied prefix is ignored
        (2, "9.9.9.9, 5.6.7.8", "9.9.9.9"),
        (1, None, "10.0.0.9"),
    ],
)
def test_client_ip_trusts_only_configured_proxy_hops(n, xff, expected):
    with override_settings(TRUSTED_PROXY_COUNT=n):
        assert client_ip(req(xff)) == expected


def test_login_throttle_cannot_be_bypassed_by_spoofing_xff(api, alice, settings):
    settings.REST_FRAMEWORK = {
        **settings.REST_FRAMEWORK,
        "DEFAULT_THROTTLE_RATES": {
            **settings.REST_FRAMEWORK["DEFAULT_THROTTLE_RATES"],
            "login": "3/min",
        },
    }
    from rest_framework.throttling import ScopedRateThrottle

    ScopedRateThrottle.THROTTLE_RATES = settings.REST_FRAMEWORK["DEFAULT_THROTTLE_RATES"]
    csrf = api.get("/api/auth/csrf/").json()["csrfToken"]
    codes = [
        api.post(
            "/api/auth/login/",
            {"email": f"x{i}@example.com", "password": "nope-nope-nope"},
            format="json",
            HTTP_X_CSRFTOKEN=csrf,
            HTTP_X_FORWARDED_FOR=f"6.6.6.{i}",
        ).status_code
        for i in range(6)
    ]
    assert 429 in codes[3:], codes


def test_account_lockout_after_repeated_failures_even_from_many_ips(alice, settings):
    settings.LOGIN_MAX_FAILURES = 4
    codes = []
    for i in range(7):
        c = APIClient()
        csrf = c.get("/api/auth/csrf/").json()["csrfToken"]
        codes.append(
            c.post(
                "/api/auth/login/",
                {"email": "alice@example.com", "password": "wrong-wrong-wrong"},
                format="json",
                HTTP_X_CSRFTOKEN=csrf,
                REMOTE_ADDR=f"7.7.7.{i}",
            ).status_code
        )
    assert codes[:4] == [400] * 4 and codes[4:] == [429] * 3
    # even the right password is refused while locked (otherwise guessing continues unimpeded)
    c = APIClient()
    csrf = c.get("/api/auth/csrf/").json()["csrfToken"]
    ok = c.post(
        "/api/auth/login/",
        {"email": "alice@example.com", "password": PASSWORD},
        format="json",
        HTTP_X_CSRFTOKEN=csrf,
    )
    assert ok.status_code == 429


def test_success_resets_failure_counter(alice, settings):
    settings.LOGIN_MAX_FAILURES = 3
    c = APIClient()
    csrf = c.get("/api/auth/csrf/").json()["csrfToken"]

    def login(pw):
        return c.post(
            "/api/auth/login/",
            {"email": "alice@example.com", "password": pw},
            format="json",
            HTTP_X_CSRFTOKEN=csrf,
        ).status_code

    assert [login("bad-bad-bad-1"), login("bad-bad-bad-2"), login(PASSWORD)] == [400, 400, 200]
    assert [login("bad-bad-bad-3"), login("bad-bad-bad-4")] == [400, 400]


def test_paid_event_below_plan_price_never_grants_access(alice):
    from billing.providers.base import ParsedEvent
    from billing.services import handle_event

    ws = Workspace.objects.for_user(alice).get()
    pro = Plan.objects.get(code="pro")

    def event(eid, amount, currency="USD"):
        return ParsedEvent(
            event_id=eid,
            type="payment.succeeded",
            workspace_id=str(ws.id),
            plan_code="pro",
            provider_payment_id=eid,
            amount_minor=amount,
            currency=currency,
            provider_ref=eid,
            raw={},
        )

    assert handle_event(event("e1", 0), "mock") == "ignored"
    assert handle_event(event("e2", pro.price_usd_minor - 1), "mock") == "ignored"
    assert handle_event(event("e3", pro.price_usd_minor, "XXX"), "mock") == "ignored"
    ws.refresh_from_db()
    assert ws.plan == "free"
    assert handle_event(event("e4", pro.price_usd_minor), "mock") == "processed"
    ws.refresh_from_db()
    assert ws.plan == "pro"


def test_webhook_with_non_uuid_workspace_is_ignored_not_500():
    from billing.providers.base import ParsedEvent
    from billing.services import handle_event

    ev = ParsedEvent(
        event_id="z1",
        type="payment.succeeded",
        workspace_id="not-a-uuid",
        plan_code="pro",
        provider_payment_id="z1",
        amount_minor=10**6,
        currency="USD",
        provider_ref="z1",
        raw={},
    )
    assert handle_event(ev, "mock") == "ignored"
