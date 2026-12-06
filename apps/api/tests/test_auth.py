import re

import pytest
from django.core import mail
from rest_framework.test import APIClient

from accounts.models import User
from audit.models import AuditEvent
from tests.conftest import PASSWORD
from workspaces.models import Membership, Role, Workspace

pytestmark = pytest.mark.django_db


def test_signup_creates_user_personal_workspace_and_session(api):
    r = api.post("/api/auth/signup/", {"email": "New@Example.com", "password": PASSWORD})
    assert r.status_code == 201
    user = User.objects.get(email="new@example.com")
    ws = Workspace.objects.get(is_personal=True)
    assert Membership.objects.get(workspace=ws, user=user).role == Role.OWNER
    assert api.get("/api/auth/me/").json()["email"] == "new@example.com"


def test_signup_rejects_weak_password_and_duplicate(api, alice):
    assert (
        api.post("/api/auth/signup/", {"email": "x@example.com", "password": "123"}).status_code
        == 400
    )
    assert (
        api.post(
            "/api/auth/signup/", {"email": "ALICE@example.com", "password": PASSWORD}
        ).status_code
        == 400
    )


def test_login_logout(api, alice):
    assert api.get("/api/auth/me/").status_code == 403
    assert (
        api.post(
            "/api/auth/login/", {"email": "alice@example.com", "password": PASSWORD}
        ).status_code
        == 200
    )
    assert api.get("/api/auth/me/").status_code == 200
    assert api.post("/api/auth/logout/").status_code == 204
    assert api.get("/api/auth/me/").status_code == 403


def test_bad_login_is_generic_and_rate_limited(api, alice):
    for _ in range(5):
        r = api.post("/api/auth/login/", {"email": "alice@example.com", "password": "wrong"})
        assert r.status_code == 400
    assert (
        api.post(
            "/api/auth/login/", {"email": "alice@example.com", "password": PASSWORD}
        ).status_code
        == 429
    )


def test_csrf_enforced_on_login():
    client = APIClient(enforce_csrf_checks=True)
    r = client.post("/api/auth/login/", {"email": "a@example.com", "password": "x"})
    assert r.status_code == 403
    token = client.get("/api/auth/csrf/").json()["csrfToken"]
    r = client.post(
        "/api/auth/login/", {"email": "a@example.com", "password": "x"}, HTTP_X_CSRFTOKEN=token
    )
    assert r.status_code == 400  # CSRF passed; credentials wrong


def test_session_cookie_flags(api, alice):
    r = api.post("/api/auth/login/", {"email": "alice@example.com", "password": PASSWORD})
    cookie = r.cookies["sessionid"]
    assert cookie["httponly"] and cookie["samesite"] == "Lax"


def test_password_reset_flow_and_no_enumeration(api, alice, django_capture_on_commit_callbacks):
    with django_capture_on_commit_callbacks(execute=True):
        unknown = api.post("/api/auth/password-reset/", {"email": "nobody@example.com"})
        known = api.post("/api/auth/password-reset/", {"email": "alice@example.com"})
    assert unknown.status_code == known.status_code == 200
    assert unknown.json() == known.json()
    assert len(mail.outbox) == 1
    m = re.search(r"uid=([^&]+)&token=(\S+)", mail.outbox[0].body)
    new_pw = "Another-Str0ng-pass-77"
    r = api.post(
        "/api/auth/password-reset/confirm/", {"uid": m[1], "token": m[2], "password": new_pw}
    )
    assert r.status_code == 200
    assert (
        api.post("/api/auth/login/", {"email": "alice@example.com", "password": new_pw}).status_code
        == 200
    )
    # token is single-use
    again = api.post(
        "/api/auth/password-reset/confirm/", {"uid": m[1], "token": m[2], "password": PASSWORD}
    )
    assert again.status_code == 400


def test_audit_events_written_without_secrets(api, alice):
    api.post("/api/auth/login/", {"email": "alice@example.com", "password": "wrong-password-1"})
    api.post("/api/auth/login/", {"email": "alice@example.com", "password": PASSWORD})
    api.post("/api/auth/logout/")
    actions = set(AuditEvent.objects.values_list("action", flat=True))
    assert {"auth.login_failed", "auth.login", "auth.logout"} <= actions
    blob = " ".join(str(e.metadata) for e in AuditEvent.objects.all())
    assert PASSWORD not in blob and "wrong-password-1" not in blob
