from datetime import timedelta

import pytest
from django.core.management import call_command
from django.utils import timezone

from accounts.invites import create_invite
from accounts.models import Invite, User
from audit.models import AuditEvent
from tests.conftest import PASSWORD

pytestmark = pytest.mark.django_db


@pytest.fixture(autouse=True)
def invite_only(settings):
    settings.REGISTRATION_MODE = "invite"


def signup(api, email="friend@example.com", code=None, **extra):
    body = {"email": email, "password": PASSWORD, **extra}
    if code is not None:
        body["invite_code"] = code
    return api.post("/api/auth/signup/", body, format="json")


def test_signup_without_invite_is_refused_and_creates_nothing(api):
    r = signup(api)
    assert r.status_code == 403 and r.json()["code"] == "invite_required"
    assert User.objects.count() == 0
    assert AuditEvent.objects.filter(action="auth.signup_rejected").exists()


def test_valid_invite_signs_up_once_and_is_single_use(api):
    invite, code = create_invite("Friend@Example.com")
    assert signup(api, code=code).status_code == 201
    assert Invite.objects.get(pk=invite.pk).used_by.email == "friend@example.com"
    other = type(api)()
    assert signup(other, "friend2@example.com", code).status_code == 403
    again = type(api)()
    assert signup(again, "friend@example.com", code).status_code == 403  # already used


def test_invite_is_bound_to_its_email(api):
    _, code = create_invite("friend@example.com")
    assert signup(api, "attacker@example.com", code).status_code == 403
    assert User.objects.count() == 0
    assert signup(api, "friend@example.com", code).status_code == 201  # the invite was not burned


@pytest.mark.parametrize("how", ["expired", "revoked", "garbage"])
def test_expired_revoked_and_unknown_invites_are_refused(api, how):
    invite, code = create_invite("friend@example.com")
    if how == "expired":
        Invite.objects.filter(pk=invite.pk).update(expires_at=timezone.now() - timedelta(seconds=1))
    if how == "revoked":
        Invite.objects.filter(pk=invite.pk).update(revoked_at=timezone.now())
    if how == "garbage":
        code = "x" * 24
    assert signup(api, code=code).status_code == 403


def test_error_does_not_reveal_whether_an_account_or_invite_exists(api, alice):
    # Same status/body for: existing account without invite, unknown email, bad code.
    bodies = {
        str(signup(type(api)(), "alice@example.com").json()),
        str(signup(type(api)(), "nobody@example.com").json()),
        str(signup(type(api)(), "nobody@example.com", "nope").json()),
    }
    assert len(bodies) == 1


def test_invite_codes_are_stored_hashed(api):
    invite, code = create_invite("friend@example.com")
    assert code not in invite.code_hash and len(invite.code_hash) == 64


def test_registration_mode_endpoint_and_open_mode(api, settings):
    assert api.get("/api/auth/registration/").json() == {"mode": "invite"}
    settings.REGISTRATION_MODE = "open"
    assert api.get("/api/auth/registration/").json() == {"mode": "open"}
    assert signup(api).status_code == 201


def test_create_invite_command_prints_code_once(capsys):
    call_command("create_invite", "friend@example.com", "--days", "3")
    out = capsys.readouterr().out
    code = out.split("Code: ")[1].strip()
    assert Invite.objects.get().email == "friend@example.com"
    assert code and code not in Invite.objects.get().code_hash


def test_invite_gate_is_not_bypassed_by_other_content_types(api):
    r = api.post(
        "/api/auth/signup/", {"email": "x@example.com", "password": PASSWORD}
    )  # form-encoded
    assert r.status_code == 403
    r = api.post("/api/auth/signup/", "[]", content_type="application/json")
    assert r.status_code == 403
