import sys
import types

import pytest
from django.test import override_settings

from ai_gateway import crypto
from ai_gateway.models import ProviderCredential
from tests.helpers import parse_sse, set_free_limits
from usage.models import UsageEvent
from workspaces.models import Membership, Workspace

pytestmark = pytest.mark.django_db
KEY = "sk-secret-abcdef123456"


@pytest.fixture
def ws(alice, api):
    api.force_authenticate(alice)
    return Workspace.objects.for_user(alice).get()


def test_save_encrypts_and_never_returns_key(api, ws):
    base = f"/api/workspaces/{ws.id}/credentials/"
    r = api.post(base, {"provider": "openai", "api_key": KEY})
    assert r.status_code == 201 and KEY not in r.content.decode()
    assert r.json()["last4"] == KEY[-4:]
    cred = ProviderCredential.objects.get()
    assert KEY not in cred.encrypted_key and crypto.decrypt(cred.encrypted_key) == KEY
    assert KEY not in api.get(base).content.decode()


def test_delete_and_audit_has_no_key(api, ws):
    from audit.models import AuditEvent

    base = f"/api/workspaces/{ws.id}/credentials/"
    api.post(base, {"provider": "openai", "api_key": KEY})
    assert api.delete(f"{base}openai/").status_code == 204
    assert ProviderCredential.objects.count() == 0
    assert api.delete(f"{base}openai/").status_code == 404
    assert KEY not in " ".join(str(e.metadata) for e in AuditEvent.objects.all())


def test_invalid_provider_rejected(api, ws):
    r = api.post(f"/api/workspaces/{ws.id}/credentials/", {"provider": "mock", "api_key": KEY})
    assert r.status_code == 400


def test_members_cannot_manage_keys(api, ws, bob):
    Membership.objects.create(workspace=ws, user=bob, role="member")
    api.force_authenticate(bob)
    r = api.post(f"/api/workspaces/{ws.id}/credentials/", {"provider": "openai", "api_key": KEY})
    assert r.status_code == 403


def test_test_endpoint_reports_disabled_then_uses_provider(api, ws, monkeypatch):
    base = f"/api/workspaces/{ws.id}/credentials/"
    api.post(base, {"provider": "openai", "api_key": KEY})
    assert api.post(f"{base}openai/test/").json()["ok"] is False
    seen = {}

    class Fake:
        def complete(self, req):
            seen["called"] = True

    monkeypatch.setattr(
        "ai_gateway.views.provider_for", lambda route: (seen.update(key=route.api_key), Fake())[1]
    )
    with override_settings(AI_ALLOW_LIVE_CALLS=True):
        assert api.post(f"{base}openai/test/").json() == {"ok": True}
    assert seen["key"] == KEY and seen["called"]


def _fake_litellm(monkeypatch, calls):
    def completion(**kw):
        calls.append(kw)
        usage = types.SimpleNamespace(prompt_tokens=7, completion_tokens=3)
        if kw.get("stream"):

            def gen():
                for t in ("Hel", "lo"):
                    delta = types.SimpleNamespace(content=t)
                    yield types.SimpleNamespace(
                        choices=[types.SimpleNamespace(delta=delta)], usage=None
                    )
                yield types.SimpleNamespace(choices=[], usage=usage)

            return gen()
        msg = types.SimpleNamespace(content="Hello")
        return types.SimpleNamespace(choices=[types.SimpleNamespace(message=msg)], usage=usage)

    monkeypatch.setitem(sys.modules, "litellm", types.SimpleNamespace(completion=completion))


def test_byok_chat_uses_user_key_skips_platform_limits_and_records_source(api, ws, monkeypatch):
    calls: list = []
    _fake_litellm(monkeypatch, calls)
    api.post(f"/api/workspaces/{ws.id}/credentials/", {"provider": "openai", "api_key": KEY})
    cid = api.post(f"/api/workspaces/{ws.id}/conversations/", {}).json()["id"]
    set_free_limits(daily_tokens=1, monthly_tokens=1, daily_messages=0)
    with override_settings(AI_ALLOW_LIVE_CALLS=True):
        r = api.post(
            f"/api/workspaces/{ws.id}/conversations/{cid}/messages/",
            {"content": "hi", "model": "openai-large"},
        )  # pro-only model, but BYOK
        events = parse_sse(b"".join(r.streaming_content))
    assert r.status_code == 200 and events[-1][0] == "done"
    assert calls[0]["api_key"] == KEY and calls[0]["model"] == "openai/gpt-4o"
    ev = UsageEvent.objects.get()
    assert (ev.provider, ev.model, ev.key_source) == ("openai", "openai-large", "byok")
    assert (ev.input_tokens, ev.output_tokens) == (7, 3)


def test_platform_model_without_server_key_is_not_configured(api, ws):
    cid = api.post(f"/api/workspaces/{ws.id}/conversations/", {}).json()["id"]
    with override_settings(AI_ALLOW_LIVE_CALLS=True, OPENAI_API_KEY=""):
        r = api.post(
            f"/api/workspaces/{ws.id}/conversations/{cid}/messages/",
            {"content": "hi", "model": "openai-mini"},
        )
    assert r.status_code == 403 and "not configured" in r.json()["detail"]


def test_models_endpoint_marks_availability(api, ws):
    data = {m["id"]: m for m in api.get(f"/api/workspaces/{ws.id}/models/").json()}
    assert data["mock-1"]["available"] and data["mock-1"]["default"]
    assert not data["openai-mini"]["available"]  # live calls disabled
    assert data["openai-large"]["key_source"] is None  # free plan, no key
    api.post(f"/api/workspaces/{ws.id}/credentials/", {"provider": "openai", "api_key": KEY})
    with override_settings(AI_ALLOW_LIVE_CALLS=True):
        data = {m["id"]: m for m in api.get(f"/api/workspaces/{ws.id}/models/").json()}
    assert data["openai-large"]["key_source"] == "byok" and data["openai-large"]["available"]


def test_usage_summary(api, ws):
    d = api.get(f"/api/workspaces/{ws.id}/usage/").json()
    assert d["plan"] == "free" and d["daily_tokens"]["used"] == 0


def test_verify_byok_command_detects_wrong_key(db, alice, settings):
    from io import StringIO

    from django.core.management import CommandError, call_command

    from ai_gateway import crypto
    from ai_gateway.models import ProviderCredential
    from workspaces.models import Workspace

    ws = Workspace.objects.for_user(alice).get()
    ProviderCredential.objects.create(
        workspace=ws,
        provider="openai",
        encrypted_key=crypto.encrypt("sk-test-abcd1234"),
        last4="1234",
    )
    out = StringIO()
    call_command("verify_byok", stdout=out)
    assert "ok=1 failed=0" in out.getvalue() and "sk-test" not in out.getvalue()
    settings.FIELD_ENCRYPTION_KEY = (
        "Zm9vYmFyZm9vYmFyZm9vYmFyZm9vYmFyZm9vYmFyMDA="  # a different key
    )
    with pytest.raises(CommandError):
        call_command("verify_byok", stdout=StringIO())


def test_verify_byok_min_rejects_a_vacuous_pass(db):
    from io import StringIO

    from django.core.management import CommandError, call_command

    call_command("verify_byok", stdout=StringIO())  # empty table passes by default
    with pytest.raises(CommandError, match="at least 1"):
        call_command("verify_byok", "--min", "1", stdout=StringIO())
