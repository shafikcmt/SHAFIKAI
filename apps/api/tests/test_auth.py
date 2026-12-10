import re

import pytest
from django.core import mail
from rest_framework.test import APIClient

from accounts.models import User
from audit.models import AuditEvent
from workspaces.models import Membership, Role

from .conftest import PASSWORD

pytestmark = pytest.mark.django_db


def test_signup_creates_user_personal_workspace_and_session(api: APIClient) -> None:
    res = api.post(
        "/api/auth/signup/",
        {"name": "Nusrat", "email": "Nusrat@Example.com", "password": PASSWORD},
        format="json",
    )
    assert res.status_code == 201, res.content
    body = res.json()
    assert body["user"]["email"] == "nusrat@example.com"
    assert len(body["workspaces"]) == 1
    assert body["workspaces"][0]["is_personal"] is True
    assert body["workspaces"][0]["role"] == Role.OWNER
    user = User.objects.get(email="nusrat@example.com")
    assert Membership.objects.filter(user=user, role=Role.OWNER).count() == 1
    # logged in by the session cookie
    assert api.get("/api/auth/me/").status_code == 200
    assert AuditEvent.objects.filter(action="auth.signup", actor=user).exists()


def test_signup_rejects_duplicate_email_and_weak_password(api: APIClient, make_user) -> None:
    make_user(email="dup@example.com")
    res = api.post(
        "/api/auth/signup/",
        {"name": "X", "email": "DUP@example.com", "password": PASSWORD},
        format="json",
    )
    assert res.status_code == 400
    res = api.post(
        "/api/auth/signup/", {"name": "X", "email": "new@example.com", "password": "123"}
    )
    assert res.status_code == 400


def test_login_logout_flow_and_audit(api: APIClient, make_user) -> None:
    user = make_user()
    assert api.get("/api/auth/me/").status_code == 403
    res = api.post("/api/auth/login/", {"email": "RAHIM@example.com", "password": PASSWORD})
    assert res.status_code == 200
    assert res.json()["user"]["name"] == "Rahim"
    assert api.post("/api/auth/logout/").status_code == 204
    assert api.get("/api/auth/me/").status_code == 403
    actions = set(AuditEvent.objects.filter(actor=user).values_list("action", flat=True))
    assert {"auth.login", "auth.logout"} <= actions


def test_failed_login_is_generic_and_audited_without_password(api: APIClient, make_user) -> None:
    make_user()
    res = api.post("/api/auth/login/", {"email": "rahim@example.com", "password": "wrong-pass"})
    assert res.status_code == 400
    assert res.json()["detail"] == "Email or password is incorrect."
    res2 = api.post("/api/auth/login/", {"email": "nobody@example.com", "password": "wrong-pass"})
    assert res2.json() == res.json()
    event = AuditEvent.objects.filter(action="auth.login_failed").first()
    assert event is not None
    assert "password" not in str(event.payload).lower() or "[redacted]" in str(event.payload)
    assert "wrong-pass" not in str(event.payload)


def test_login_is_rate_limited(api: APIClient, make_user, settings) -> None:
    make_user()
    for _ in range(10):
        api.post("/api/auth/login/", {"email": "rahim@example.com", "password": "bad"})
    res = api.post("/api/auth/login/", {"email": "rahim@example.com", "password": PASSWORD})
    assert res.status_code == 429


def test_login_requires_csrf_token() -> None:
    client = APIClient(enforce_csrf_checks=True)
    res = client.post("/api/auth/login/", {"email": "a@example.com", "password": "x"})
    assert res.status_code == 403
    client.get("/api/auth/csrf/")
    token = client.cookies["csrftoken"].value
    res = client.post(
        "/api/auth/login/",
        {"email": "a@example.com", "password": "x"},
        HTTP_X_CSRFTOKEN=token,
    )
    assert res.status_code == 400  # CSRF passed; credentials wrong


def test_update_profile_language(api: APIClient, make_user) -> None:
    user = make_user()
    api.force_authenticate(user)
    res = api.patch("/api/auth/me/", {"language": "bn", "name": "রহিম"}, format="json")
    assert res.status_code == 200
    assert res.json()["user"] == {
        "id": str(user.id),
        "email": user.email,
        "name": "রহিম",
        "language": "bn",
        "is_staff": False,
    }
    assert api.patch("/api/auth/me/", {"language": "fr"}, format="json").status_code == 400
    # Staff status is read-only through the API.
    api.patch("/api/auth/me/", {"is_staff": True}, format="json")
    user.refresh_from_db()
    assert user.is_staff is False


def test_password_reset_flow(api: APIClient, make_user) -> None:
    make_user()
    res = api.post("/api/auth/password-reset/", {"email": "rahim@example.com"})
    unknown = api.post("/api/auth/password-reset/", {"email": "ghost@example.com"})
    assert res.status_code == unknown.status_code == 200
    assert res.json() == unknown.json()
    assert len(mail.outbox) == 1
    match = re.search(r"uid=([^&\s]+)&token=([^\s]+)", mail.outbox[0].body)
    assert match
    uid, token = match.groups()
    bad = api.post(
        "/api/auth/password-reset/confirm/",
        {"uid": uid, "token": "nope", "new_password": "Another-Pass-2026!"},
    )
    assert bad.status_code == 400
    ok = api.post(
        "/api/auth/password-reset/confirm/",
        {"uid": uid, "token": token, "new_password": "Another-Pass-2026!"},
    )
    assert ok.status_code == 200
    # token is single-use: password hash changed, so the same token no longer validates
    again = api.post(
        "/api/auth/password-reset/confirm/",
        {"uid": uid, "token": token, "new_password": "Third-Pass-2026!"},
    )
    assert again.status_code == 400
    login = api.post(
        "/api/auth/login/", {"email": "rahim@example.com", "password": "Another-Pass-2026!"}
    )
    assert login.status_code == 200
