"""Release-gate sweeps over EVERY routed endpoint (so new endpoints are covered automatically)."""

import re
import uuid

import pytest
from django.urls import URLPattern, URLResolver, get_resolver
from rest_framework.test import APIClient

from tests.conftest import PASSWORD
from workspaces.models import Workspace

pytestmark = pytest.mark.django_db

METHODS = ["get", "post", "put", "patch", "delete"]
# Endpoints that are public by design (each authenticates some other way or serves public data).
PUBLIC = {
    "api/health/",
    "api/auth/csrf/",
    "api/auth/signup/",
    "api/auth/registration/",
    "api/auth/login/",
    "api/auth/password-reset/",
    "api/auth/password-reset/confirm/",
    "api/billing/plans/",
    "api/billing/webhooks/<str:provider>/",
    "api/channels/telegram/webhook/",
    "api/desktop/token/",
    "api/dev/mock-completion/",
}


def _routes(patterns=None, prefix=""):
    for p in patterns if patterns is not None else get_resolver().url_patterns:
        if isinstance(p, URLResolver):
            yield from _routes(p.url_patterns, prefix + str(p.pattern))
        elif isinstance(p, URLPattern):
            yield prefix + str(p.pattern)


def api_routes():
    return sorted({r for r in _routes() if r.startswith("api/")})


def fill(route: str, ws: uuid.UUID | None) -> str:
    def sub(m):
        kind, name = m.group(1), m.group(2)
        if name == "ws" and ws:
            return str(ws)
        return str(uuid.uuid4()) if kind == "uuid" else "openai"

    return "/" + re.sub(r"<(?:(\w+):)?(\w+)>", lambda m: sub(m) if m.group(1) else "x", route)


def test_route_inventory_is_not_empty():
    routes = set(api_routes())
    assert len(routes) > 50
    assert PUBLIC <= routes, PUBLIC - routes  # the allowlist must not go stale


def test_every_non_public_endpoint_rejects_anonymous_clients():
    anon = APIClient()
    bad = []
    for route in api_routes():
        if route in PUBLIC or "admin" in route:
            continue
        url = fill(route, uuid.uuid4())
        for m in METHODS:
            r = getattr(anon, m)(url, {}, format="json")
            if r.status_code not in (401, 403, 404, 405):
                bad.append((m, route, r.status_code))
    assert not bad, bad


def test_every_workspace_endpoint_hides_other_tenants_data(alice, bob):
    alices = Workspace.objects.for_user(alice).get()
    intruder = APIClient()
    assert intruder.login(username="bob@example.com", password=PASSWORD)
    bad, probed = [], 0
    for route in api_routes():
        if "<uuid:ws>" not in route and "<uuid:pk>" not in route:
            continue
        if route.startswith("api/desktop/"):
            continue
        # workspaces/<pk>/ routes use pk as the workspace id
        url = fill(route.replace("<uuid:pk>", "<uuid:ws>"), alices.id)
        for m in METHODS:
            r = getattr(intruder, m)(url, {}, format="json")
            probed += 1
            if r.status_code not in (404, 405):  # 405 = verb not routed; never 200/201/403/500
                bad.append((m, route, r.status_code))
    assert probed > 100
    assert not bad, bad
