import json
import uuid

import pytest
from rest_framework.test import APIClient

from ai_gateway.crypto import decrypt
from ai_gateway.models import AIModel, ProviderCredential, Vendor
from ai_gateway.providers import MockProvider
from audit.models import AuditEvent
from conversations.models import Conversation, Message
from usage.models import KeySource, Plan, UsageEvent, UsageReservation
from workspaces.models import Membership, Role, Workspace

# Agent nodes run on a LangGraph worker thread with its own DB connection, so these tests
# commit for real; serialized_rollback restores the seeded plan and mock model.
pytestmark = pytest.mark.django_db(transaction=True, serialized_rollback=True)


def parse_sse(chunks) -> list[tuple[str, dict]]:
    events = []
    for block in b"".join(chunks).decode().strip().split("\n\n"):
        lines = dict(line.split(": ", 1) for line in block.splitlines())
        events.append((lines["event"], json.loads(lines["data"])))
    return events


@pytest.fixture
def alice(make_user):
    return make_user(email="alice@example.com", name="Alice")


@pytest.fixture
def ws(alice) -> Workspace:
    return Workspace.objects.get(memberships__user=alice)


@pytest.fixture
def client(api: APIClient, alice) -> APIClient:
    api.force_authenticate(alice)
    return api


def new_chat(client: APIClient, ws: Workspace, **data) -> str:
    res = client.post(f"/api/workspaces/{ws.id}/conversations/", data, format="json")
    assert res.status_code == 201, res.content
    return res.json()["id"]


def send(client: APIClient, ws: Workspace, chat_id: str, content: str):
    # Same Accept header as the web client.
    return client.post(
        f"/api/workspaces/{ws.id}/conversations/{chat_id}/messages/",
        {"content": content},
        format="json",
        HTTP_ACCEPT="text/event-stream, application/json;q=0.9",
    )


def test_seeded_free_plan_uses_free_gemini_model(ws: Workspace, settings) -> None:
    from ai_gateway import services as gateway

    plan = Plan.objects.get(is_default=True)
    assert plan.code == "free"
    free = plan.default_model
    assert free.key == "gemini-flash-free"
    assert free.input_price_micros_per_mtok == 0
    assert free.output_price_micros_per_mtok == 0
    # Live calls are off (CI, tests): the free plan runs on the offline mock model.
    settings.AI_ALLOW_LIVE_CALLS = False
    assert gateway.default_model(ws).vendor == Vendor.MOCK
    settings.AI_ALLOW_LIVE_CALLS = True
    assert gateway.default_model(ws).key == "gemini-flash-free"


def test_conversation_crud(client: APIClient, ws: Workspace) -> None:
    chat_id = new_chat(client, ws)
    listed = client.get(f"/api/workspaces/{ws.id}/conversations/").json()
    assert [c["id"] for c in listed] == [chat_id]
    res = client.patch(
        f"/api/workspaces/{ws.id}/conversations/{chat_id}/", {"title": "Plan"}, format="json"
    )
    assert res.json()["title"] == "Plan"
    assert res.json()["messages"] == []
    assert client.delete(f"/api/workspaces/{ws.id}/conversations/{chat_id}/").status_code == 204
    assert not Conversation.objects.filter(pk=chat_id).exists()


def test_streaming_reply_is_saved_with_usage(client: APIClient, ws: Workspace) -> None:
    chat_id = new_chat(client, ws)
    res = send(client, ws, chat_id, "hello there friend")
    assert res.status_code == 200
    assert res["Content-Type"] == "text/event-stream"
    events = parse_sse(res.streaming_content)
    names = [e[0] for e in events]
    assert names[0] == "start" and names[-1] == "done"
    assert names.count("delta") >= 2
    streamed = "".join(e[1]["text"] for e in events if e[0] == "delta")
    final = events[-1][1]["message"]
    assert final["status"] == "complete"
    assert final["content"] == streamed
    assert streamed.endswith("hello there friend")

    msgs = list(Message.objects.filter(conversation_id=chat_id))
    assert [(m.role, m.status) for m in msgs] == [("user", "complete"), ("assistant", "complete")]
    event = UsageEvent.objects.get()
    assert (event.provider, event.model_key, event.key_source) == ("mock", "mock-small", "platform")
    assert event.purpose == "agent"
    assert event.input_tokens > 3 and event.output_tokens > 0  # includes the PA system prompt
    assert msgs[1].agent_run.status == "complete" and msgs[1].agent_run.steps == 1
    assert UsageReservation.objects.get().status == UsageReservation.Status.SETTLED
    assert Conversation.objects.get(pk=chat_id).title == "hello there friend"


def test_history_is_sent_on_follow_up(client: APIClient, ws: Workspace, monkeypatch) -> None:
    seen = []
    original = MockProvider.stream

    def spy(self, request):
        seen.append([m.content for m in request.messages])
        yield from original(self, request)

    monkeypatch.setattr(MockProvider, "stream", spy)
    chat_id = new_chat(client, ws)
    list(send(client, ws, chat_id, "first").streaming_content)
    list(send(client, ws, chat_id, "second").streaming_content)
    assert seen[1][0].startswith("You are Tara")  # persona system prompt
    assert seen[1][1] == "first" and seen[1][-1] == "second" and len(seen[1]) == 4


def test_daily_limit_blocks_before_any_call(client: APIClient, ws: Workspace) -> None:
    Plan.objects.filter(code="free").update(daily_token_limit=10)
    chat_id = new_chat(client, ws)
    res = send(client, ws, chat_id, "hello")
    assert res.status_code == 429
    assert res.json()["code"] == "limit_exceeded"
    assert res.json()["period"] == "daily"
    assert "today's AI usage limit" in res.json()["detail"]
    assert not Message.objects.exists()
    assert not UsageEvent.objects.exists()


def test_monthly_limit_counts_past_usage(client: APIClient, ws: Workspace) -> None:
    UsageEvent.objects.create(
        workspace=ws,
        provider="mock",
        model_key="mock-small",
        provider_model="mock-small",
        key_source=KeySource.PLATFORM,
        input_tokens=299_900,
    )
    chat_id = new_chat(client, ws)
    res = send(client, ws, chat_id, "hello")
    assert res.status_code == 429
    assert res.json()["period"] in {"daily", "monthly"}


def test_provider_error_is_shown_and_usage_recorded(client: APIClient, ws: Workspace) -> None:
    chat_id = new_chat(client, ws)
    events = parse_sse(send(client, ws, chat_id, "[mock:error]").streaming_content)
    assert events[-1][0] == "error"
    assert events[-1][1]["detail"] == "The mock provider was asked to fail."
    reply = Message.objects.get(role="assistant")
    assert reply.status == "error"
    assert UsageEvent.objects.get().outcome == "error"


def test_cancel_stops_stream(client: APIClient, ws: Workspace) -> None:
    chat_id = new_chat(client, ws)
    res = send(client, ws, chat_id, "one two three four five six")
    stream = iter(res.streaming_content)
    start = parse_sse([next(stream)])[0][1]
    reply_id = start["assistant_message_id"]
    cancel = client.post(
        f"/api/workspaces/{ws.id}/conversations/{chat_id}/messages/{reply_id}/cancel/"
    )
    assert cancel.status_code == 202
    rest = parse_sse(list(stream))
    assert rest[-1][0] == "done"
    assert rest[-1][1]["message"]["status"] == "cancelled"
    assert not any(name == "delta" for name, _ in rest)
    # Cancelled before the model was called: nothing billed, the reservation is given back.
    assert not UsageEvent.objects.exists()
    assert UsageReservation.objects.get().status == UsageReservation.Status.RELEASED


def test_viewer_cannot_chat(api: APIClient, alice, ws: Workspace, make_user) -> None:
    viewer = make_user(email="viewer@example.com", name="Viewer")
    Membership.objects.create(workspace=ws, user=viewer, role=Role.VIEWER)
    api.force_authenticate(viewer)
    assert api.post(f"/api/workspaces/{ws.id}/conversations/", {}).status_code == 403


def test_cross_workspace_and_cross_user_access_is_404(
    client: APIClient, ws: Workspace, make_user
) -> None:
    bob = make_user(email="bob@example.com", name="Bob")
    bob_ws = Workspace.objects.get(memberships__user=bob)
    bob_chat = Conversation.objects.create(workspace=bob_ws, user=bob, title="secret")
    bob_cred = ProviderCredential.objects.create(
        workspace=bob_ws, vendor=Vendor.OPENAI, encrypted_key="x", last4="1234"
    )
    base = f"/api/workspaces/{bob_ws.id}"
    for method, url in [
        ("get", f"{base}/conversations/"),
        ("post", f"{base}/conversations/"),
        ("get", f"{base}/conversations/{bob_chat.id}/"),
        ("delete", f"{base}/conversations/{bob_chat.id}/"),
        ("post", f"{base}/conversations/{bob_chat.id}/messages/"),
        ("post", f"{base}/conversations/{bob_chat.id}/messages/{uuid.uuid4()}/cancel/"),
        ("get", f"{base}/usage/"),
        ("get", f"{base}/ai/models/"),
        ("get", f"{base}/ai/credentials/"),
        ("post", f"{base}/ai/credentials/"),
        ("delete", f"{base}/ai/credentials/{bob_cred.id}/"),
        ("post", f"{base}/ai/credentials/{bob_cred.id}/test/"),
    ]:
        assert getattr(client, method)(url).status_code == 404, url

    # Bob's chat id inside Alice's own workspace path is also not found.
    mine = f"/api/workspaces/{ws.id}"
    assert client.get(f"{mine}/conversations/{bob_chat.id}/").status_code == 404
    assert client.delete(f"{mine}/ai/credentials/{bob_cred.id}/").status_code == 404

    # A second member of Alice's workspace cannot read Alice's chats.
    carol = make_user(email="carol@example.com", name="Carol")
    Membership.objects.create(workspace=ws, user=carol, role=Role.MEMBER)
    alice_chat = new_chat(client, ws)
    client.force_authenticate(carol)
    assert client.get(f"{mine}/conversations/{alice_chat}/").status_code == 404
    assert client.get(f"{mine}/conversations/").json() == []
    assert Conversation.objects.filter(pk=bob_chat.id).exists()


def test_usage_summary(client: APIClient, ws: Workspace) -> None:
    chat_id = new_chat(client, ws)
    list(send(client, ws, chat_id, "hi").streaming_content)
    data = client.get(f"/api/workspaces/{ws.id}/usage/").json()
    assert data["plan_code"] == "free"
    assert data["daily_limit"] == 20_000
    assert data["used_today"] == UsageEvent.objects.get().total_tokens


# --- BYOK -----------------------------------------------------------------------------------


def test_byok_key_is_encrypted_and_never_returned(client: APIClient, ws: Workspace) -> None:
    secret = "sk-test-abcdefgh1234"
    res = client.post(
        f"/api/workspaces/{ws.id}/ai/credentials/",
        {"vendor": "openai", "api_key": secret},
        format="json",
    )
    assert res.status_code == 201
    assert secret not in res.content.decode()
    assert res.json()["last4"] == "1234"
    stored = ProviderCredential.objects.get()
    assert secret not in stored.encrypted_key
    assert decrypt(stored.encrypted_key) == secret
    listed = client.get(f"/api/workspaces/{ws.id}/ai/credentials/")
    assert secret not in listed.content.decode()
    audit = AuditEvent.objects.get(action="ai.credential.saved")
    assert secret not in json.dumps(audit.payload)
    assert client.delete(f"/api/workspaces/{ws.id}/ai/credentials/{stored.id}/").status_code == 204
    assert not ProviderCredential.objects.exists()


def test_viewer_cannot_manage_keys(api: APIClient, ws: Workspace, make_user) -> None:
    viewer = make_user(email="viewer@example.com", name="Viewer")
    Membership.objects.create(workspace=ws, user=viewer, role=Role.VIEWER)
    api.force_authenticate(viewer)
    res = api.post(
        f"/api/workspaces/{ws.id}/ai/credentials/",
        {"vendor": "openai", "api_key": "sk-test-abcdefgh"},
        format="json",
    )
    assert res.status_code == 403


def test_byok_key_is_used_and_bypasses_plan_allowance(
    client: APIClient, ws: Workspace, monkeypatch
) -> None:
    keys = []
    original = MockProvider.stream

    def spy(self, request):
        keys.append(request.api_key)
        yield from original(self, request)

    monkeypatch.setattr(MockProvider, "stream", spy)
    Plan.objects.filter(code="free").update(daily_token_limit=0, monthly_token_limit=0)
    client.post(
        f"/api/workspaces/{ws.id}/ai/credentials/",
        {"vendor": "mock", "api_key": "mock-key-9999"},
        format="json",
    )
    chat_id = new_chat(client, ws)
    events = parse_sse(send(client, ws, chat_id, "hello").streaming_content)
    assert events[-1][0] == "done"
    assert keys == ["mock-key-9999"]
    assert UsageEvent.objects.get().key_source == "byok"


def test_byok_failure_never_falls_back_to_platform(
    client: APIClient, ws: Workspace, monkeypatch
) -> None:
    calls = []
    original = MockProvider.stream

    def spy(self, request):
        calls.append(request.api_key)
        yield from original(self, request)

    monkeypatch.setattr(MockProvider, "stream", spy)
    client.post(
        f"/api/workspaces/{ws.id}/ai/credentials/",
        {"vendor": "mock", "api_key": "mock-key-9999"},
        format="json",
    )
    chat_id = new_chat(client, ws)
    events = parse_sse(send(client, ws, chat_id, "[mock:error]").streaming_content)
    assert events[-1][0] == "error"
    assert calls == ["mock-key-9999"]  # exactly one call, on the user's own key
    assert list(UsageEvent.objects.values_list("key_source", flat=True)) == ["byok"]


def test_model_that_needs_own_key_is_refused(client: APIClient, ws: Workspace) -> None:
    AIModel.objects.create(
        key="gpt-test",
        display_name="GPT test",
        vendor=Vendor.OPENAI,
        provider_model="openai/gpt-test",
        allow_platform_key=False,
    )
    chat_id = new_chat(client, ws, model="gpt-test")
    res = send(client, ws, chat_id, "hello")
    assert res.status_code == 409
    assert "needs your own API key" in res.json()["detail"]

    models = client.get(f"/api/workspaces/{ws.id}/ai/models/").json()
    gpt = next(m for m in models["models"] if m["key"] == "gpt-test")
    assert gpt["needs_key"] is True and gpt["usable"] is False
    assert models["default"] == "mock-small"

    # With a key but live calls off, it is still refused: no platform fallback, no network.
    client.post(
        f"/api/workspaces/{ws.id}/ai/credentials/",
        {"vendor": "openai", "api_key": "sk-test-abcdefgh"},
        format="json",
    )
    res = send(client, ws, chat_id, "hello")
    assert res.status_code == 409
    assert "Live AI calls are turned off" in res.json()["detail"]
    assert not UsageEvent.objects.exists()


def test_credential_test_endpoint(client: APIClient, ws: Workspace) -> None:
    created = client.post(
        f"/api/workspaces/{ws.id}/ai/credentials/",
        {"vendor": "mock", "api_key": "mock-key-9999"},
        format="json",
    ).json()
    res = client.post(f"/api/workspaces/{ws.id}/ai/credentials/{created['id']}/test/")
    assert res.json() == {"ok": True, "message": "The key works."}
    assert ProviderCredential.objects.get().last_test_ok is True
    assert UsageEvent.objects.get().purpose == "credential_test"


def test_credential_test_reports_live_calls_off(client: APIClient, ws: Workspace) -> None:
    created = client.post(
        f"/api/workspaces/{ws.id}/ai/credentials/",
        {"vendor": "openai", "api_key": "sk-test-abcdefgh"},
        format="json",
    ).json()
    res = client.post(f"/api/workspaces/{ws.id}/ai/credentials/{created['id']}/test/")
    assert res.json() == {"ok": False, "message": "Live AI calls are turned off on this server."}
    assert not UsageEvent.objects.exists()
