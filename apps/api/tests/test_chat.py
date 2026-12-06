import pytest
from django.test import override_settings

from conversations.models import Conversation, Message
from tests.helpers import parse_sse
from usage.models import UsageEvent, UsageReservation
from workspaces.models import Plan, Workspace

pytestmark = pytest.mark.django_db


@pytest.fixture
def ws(alice):
    return Workspace.objects.for_user(alice).get()


@pytest.fixture
def conv(api, alice, ws):
    api.force_authenticate(alice)
    r = api.post(f"/api/workspaces/{ws.id}/conversations/", {})
    assert r.status_code == 201
    return r.json()["id"]


def send(api, ws, cid, content="hello brave new world", **extra):
    return api.post(
        f"/api/workspaces/{ws.id}/conversations/{cid}/messages/", {"content": content, **extra}
    )


def test_stream_persists_messages_and_records_usage(api, ws, conv):
    r = send(api, ws, conv)
    assert r.status_code == 200 and r["Content-Type"] == "text/event-stream"
    events = parse_sse(b"".join(r.streaming_content))
    kinds = [k for k, _ in events]
    assert kinds[0] == "start" and kinds[-1] == "done" and "delta" in kinds
    streamed = "".join(d["text"] for k, d in events if k == "delta")
    msgs = list(Message.objects.filter(conversation_id=conv))
    assert [m.role for m in msgs] == ["user", "assistant"]
    assert msgs[1].content == streamed and msgs[1].status == "complete"
    ev = UsageEvent.objects.get()
    assert (ev.provider, ev.model, ev.key_source, ev.status) == ("mock", "mock-1", "platform", "ok")
    assert ev.input_tokens == 4 and ev.output_tokens > 0
    assert UsageReservation.objects.get().status == "settled"


def test_cancel_mid_stream_saves_partial_and_settles(api, ws, conv):
    r = send(api, ws, conv)
    it = iter(r.streaming_content)
    next(it), next(it)  # start + first delta
    # Simulate a client disconnect: the server closes the stream iterator (GeneratorExit).
    r._iterator.close()
    assistant = Message.objects.get(conversation_id=conv, role="assistant")
    assert assistant.status == "cancelled" and assistant.content
    assert UsageEvent.objects.get().status == "cancelled"
    assert UsageReservation.objects.get().status == "settled"  # hold released


@override_settings(
    PLAN_LIMITS={
        **__import__("django.conf").conf.settings.PLAN_LIMITS,
        "free": {"daily_tokens": 10_000, "monthly_tokens": 10_000, "daily_messages": 1},
    }
)
def test_daily_message_limit_blocks_with_clear_message(api, ws, conv):
    b"".join(send(api, ws, conv).streaming_content)
    r = send(api, ws, conv)
    assert r.status_code == 429
    assert r.json()["code"] == "limit_exceeded" and "Daily message limit" in r.json()["detail"]
    assert UsageEvent.objects.count() == 1  # blocked call made no model call


@override_settings(
    PLAN_LIMITS={
        "free": {"daily_tokens": 100, "monthly_tokens": 10**6, "daily_messages": 99},
        "starter": {},
        "pro": {},
    }
)
def test_token_budget_checked_before_call(api, ws, conv):
    r = send(api, ws, conv)  # reservation (prompt + 512 max output) exceeds 100
    assert r.status_code == 429 and "token limit" in r.json()["detail"]
    assert Message.objects.filter(conversation_id=conv).count() == 0


def test_viewer_cannot_write(api, ws, bob, conv):
    from workspaces.models import Membership

    Membership.objects.create(workspace=ws, user=bob, role="viewer")
    api.force_authenticate(bob)
    assert api.get(f"/api/workspaces/{ws.id}/conversations/").status_code == 200
    assert send(api, ws, conv).status_code == 403
    assert api.delete(f"/api/workspaces/{ws.id}/conversations/{conv}/").status_code == 403


def test_list_get_delete(api, ws, conv):
    base = f"/api/workspaces/{ws.id}/conversations/"
    b"".join(send(api, ws, conv).streaming_content)
    assert len(api.get(base).json()) == 1
    detail = api.get(f"{base}{conv}/").json()
    assert len(detail["messages"]) == 2 and detail["title"] == "hello brave new world"
    assert api.delete(f"{base}{conv}/").status_code == 204
    assert Conversation.objects.count() == 0


def test_model_not_in_plan_is_refused_not_silently_swapped(api, ws, conv):
    with override_settings(AI_ALLOW_LIVE_CALLS=True, OPENAI_API_KEY="platform-key-xxxx"):
        ok = send(api, ws, conv, model="openai-mini")  # free plan includes it
        assert ok.status_code == 200
        ws.plan = Plan.FREE
        r = send(api, ws, conv, model="openai-large")  # pro only, no BYOK
    assert r.status_code == 403 and "not included in your plan" in r.json()["detail"]


def test_unknown_model_and_live_disabled(api, ws, conv):
    assert send(api, ws, conv, model="nope").status_code == 403
    r = send(api, ws, conv, model="openai-mini")
    assert r.status_code == 403 and "disabled" in r.json()["detail"]
