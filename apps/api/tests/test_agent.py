import json
import uuid
from datetime import timedelta

import pytest
from django.utils import timezone
from rest_framework.test import APIClient

from agents.models import AgentRun, Approval
from memory import services as memory
from memory.models import MemoryItem, Note
from tasks import services as task_services
from tasks.models import Digest, DigestSetting, Reminder
from usage.models import UsageEvent
from workspaces.models import Membership, Role, Workspace

# Agent nodes run on a LangGraph worker thread with its own DB connection.
pytestmark = pytest.mark.django_db(transaction=True, serialized_rollback=True)


def parse_sse(chunks) -> list[tuple[str, dict]]:
    out = []
    for block in b"".join(chunks).decode().strip().split("\n\n"):
        lines = dict(line.split(": ", 1) for line in block.splitlines())
        out.append((lines["event"], json.loads(lines["data"])))
    return out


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


def ask(client: APIClient, ws: Workspace, text: str) -> list[tuple[str, dict]]:
    chat = client.post(f"/api/workspaces/{ws.id}/conversations/", {}, format="json").json()
    res = client.post(
        f"/api/workspaces/{ws.id}/conversations/{chat['id']}/messages/",
        {"content": text},
        format="json",
    )
    assert res.status_code == 200, res.content
    return parse_sse(res.streaming_content)


def future(hours: int = 2) -> str:
    return (timezone.now() + timedelta(hours=hours)).isoformat(timespec="minutes")


def test_read_tool_runs_without_approval(client, ws, settings) -> None:
    settings.WEB_SEARCH_BACKEND = "mock"
    events = ask(client, ws, '[tool:web_search {"query": "cotton price"}]')
    tool = next(d for name, d in events if name == "tool")
    assert tool["status"] == "done" and tool["risk"] == "read"
    assert "Result 1 for cotton price" in tool["result"]
    assert events[-1][0] == "done"
    assert "Done." in events[-1][1]["message"]["content"]
    assert events[-1][1]["message"]["tool_log"][0]["tool"] == "web_search"
    run = AgentRun.objects.get()
    assert run.status == "complete" and run.steps == 2
    assert UsageEvent.objects.filter(purpose="agent").count() == 2  # one per model step
    assert not Approval.objects.exists()


def test_write_tool_needs_approval_then_runs(client, ws) -> None:
    due = future()
    events = ask(client, ws, f'[tool:create_reminder {{"text": "Call Rahim", "due_at": "{due}"}}]')
    tool = next(d for name, d in events if name == "tool")
    assert tool["status"] == "needs_approval"
    assert not Reminder.objects.exists()  # nothing written yet
    assert AgentRun.objects.get().status == "waiting"

    approval_id = tool["approval_id"]
    pending = client.get(f"/api/workspaces/{ws.id}/approvals/?status=pending").json()
    assert [a["id"] for a in pending] == [approval_id]

    res = client.post(f"/api/workspaces/{ws.id}/approvals/{approval_id}/approve/")
    assert res.json()["status"] == "executed"
    assert Reminder.objects.get().text == "Call Rahim"
    # A second click does not run it twice.
    client.post(f"/api/workspaces/{ws.id}/approvals/{approval_id}/approve/")
    assert Reminder.objects.count() == 1


def test_rejected_tool_never_runs(client, ws) -> None:
    events = ask(client, ws, '[tool:save_note {"title": "Secret plan"}]')
    approval_id = next(d for n, d in events if n == "tool")["approval_id"]
    res = client.post(f"/api/workspaces/{ws.id}/approvals/{approval_id}/reject/")
    assert res.json()["status"] == "rejected"
    client.post(f"/api/workspaces/{ws.id}/approvals/{approval_id}/approve/")
    assert not Note.objects.exists()


def test_bad_tool_arguments_are_reported_not_saved(client, ws) -> None:
    events = ask(client, ws, '[tool:create_reminder {"text": "x", "due_at": "tomorrow"}]')
    tool = next(d for n, d in events if n == "tool")
    assert tool["status"] == "error"
    assert "ISO 8601" in tool["result"]
    assert not Approval.objects.exists()


def test_step_cap_stops_the_run(client, ws, settings) -> None:
    settings.AGENT_MAX_STEPS = 1
    settings.WEB_SEARCH_BACKEND = "mock"
    events = ask(client, ws, '[tool:web_search {"query": "x"}]')
    final = events[-1][1]["message"]
    assert final["status"] == "complete"
    assert "Stopped after 1 steps" in final["content"]
    run = AgentRun.objects.get()
    assert run.status == "stopped" and run.steps == 1


def test_remember_saves_memory_after_approval_and_recall_is_scoped(client, ws, make_user) -> None:
    events = ask(client, ws, '[tool:remember {"content": "I prefer meetings after 11 AM"}]')
    approval_id = next(d for n, d in events if n == "tool")["approval_id"]
    assert not MemoryItem.objects.exists()
    client.post(f"/api/workspaces/{ws.id}/approvals/{approval_id}/approve/")
    item = MemoryItem.objects.get()

    alice = item.user
    hits = memory.recall(workspace=ws, user=alice, query="when do I like meetings?")
    assert [m.content for m in hits] == ["I prefer meetings after 11 AM"]

    # Another workspace, and another member of the same workspace, recall nothing.
    bob = make_user(email="bob@example.com", name="Bob")
    bob_ws = Workspace.objects.get(memberships__user=bob)
    assert memory.recall(workspace=bob_ws, user=bob, query="meetings after 11") == []
    Membership.objects.create(workspace=ws, user=bob, role=Role.MEMBER)
    assert memory.recall(workspace=ws, user=bob, query="meetings after 11") == []


def test_memory_is_used_in_the_system_prompt(client, ws, alice, monkeypatch) -> None:
    from ai_gateway.providers import MockProvider

    memory.save_memory(workspace=ws, user=alice, content="My office is in Gulshan")
    prompts = []
    original = MockProvider.stream

    def spy(self, request):
        prompts.append(request.messages[0].content)
        yield from original(self, request)

    monkeypatch.setattr(MockProvider, "stream", spy)
    ask(client, ws, "where is my office?")
    assert "My office is in Gulshan" in prompts[0]


def test_memory_view_edit_export_delete(client, ws) -> None:
    base = f"/api/workspaces/{ws.id}/memory/"
    created = client.post(base, {"content": "Likes tea"}, format="json").json()
    client.patch(f"{base}{created['id']}/", {"content": "Likes green tea"}, format="json")
    assert [m["content"] for m in client.get(base).json()] == ["Likes green tea"]
    export = client.get(f"{base}export/")
    assert export["Content-Disposition"].startswith("attachment")
    assert json.loads(export.content)["memories"][0]["content"] == "Likes green tea"
    assert client.delete(f"{base}{created['id']}/").status_code == 204
    assert client.get(base).json() == []


def test_persona_settings_change_the_prompt(client, ws, monkeypatch) -> None:
    from ai_gateway.providers import MockProvider

    res = client.patch(
        f"/api/workspaces/{ws.id}/persona/",
        {"name": "Mitu", "language": "bn", "personality": "concise"},
        format="json",
    )
    assert res.json()["name"] == "Mitu"
    prompts = []
    original = MockProvider.stream

    def spy(self, request):
        prompts.append(request.messages[0].content)
        yield from original(self, request)

    monkeypatch.setattr(MockProvider, "stream", spy)
    events = ask(client, ws, "hello")
    assert events[0][1]["persona"] == "Mitu"
    assert prompts[0].startswith("You are Mitu") and "Reply in Bangla." in prompts[0]


def test_persona_time_zone_and_voice(client, ws, monkeypatch) -> None:
    from ai_gateway.providers import MockProvider

    url = f"/api/workspaces/{ws.id}/persona/"
    assert client.get(url).json()["time_zone"] == "Asia/Dhaka"
    res = client.patch(url, {"time_zone": "Asia/Riyadh", "voice": "calm"}, format="json")
    assert res.status_code == 200
    assert res.json()["time_zone"] == "Asia/Riyadh" and res.json()["voice"] == "calm"
    prompts = []
    original = MockProvider.stream

    def spy(self, request):
        prompts.append(request.messages[0].content)
        yield from original(self, request)

    monkeypatch.setattr(MockProvider, "stream", spy)
    ask(client, ws, "what time is it")
    assert "+03:00 (Asia/Riyadh)" in prompts[0]


def test_persona_rejects_bad_values(client, ws) -> None:
    url = f"/api/workspaces/{ws.id}/persona/"
    for body in (
        {"time_zone": "Mars/Base"},
        {"time_zone": "../etc/passwd"},
        {"voice": "robot"},
        {"name": "   "},
    ):
        res = client.patch(url, body, format="json")
        assert res.status_code == 400, body
    assert client.get(url).json()["time_zone"] == "Asia/Dhaka"


def test_viewer_cannot_change_anything(api, ws, make_user) -> None:
    viewer = make_user(email="viewer@example.com", name="Viewer")
    Membership.objects.create(workspace=ws, user=viewer, role=Role.VIEWER)
    api.force_authenticate(viewer)
    base = f"/api/workspaces/{ws.id}"
    assert api.patch(f"{base}/persona/", {"name": "X"}, format="json").status_code == 403
    assert api.post(f"{base}/memory/", {"content": "x"}, format="json").status_code == 403
    assert api.post(f"{base}/notes/", {"title": "x"}, format="json").status_code == 403
    assert api.patch(f"{base}/digest/", {"enabled": True}, format="json").status_code == 403
    assert api.get(f"{base}/persona/").status_code == 200


def test_cross_workspace_and_cross_user_access_is_404(client, ws, make_user) -> None:
    bob = make_user(email="bob@example.com", name="Bob")
    bob_ws = Workspace.objects.get(memberships__user=bob)
    approval = Approval.objects.create(
        workspace=bob_ws, user=bob, tool="save_note", risk="write", summary="x"
    )
    mem = memory.save_memory(workspace=bob_ws, user=bob, content="Bob's secret")
    note = Note.objects.create(workspace=bob_ws, user=bob, title="Bob's note")
    rem = Reminder.objects.create(
        workspace=bob_ws, user=bob, text="Bob", due_at=timezone.now() + timedelta(days=1)
    )
    base = f"/api/workspaces/{bob_ws.id}"
    for method, url in [
        ("get", f"{base}/persona/"),
        ("patch", f"{base}/persona/"),
        ("get", f"{base}/approvals/"),
        ("post", f"{base}/approvals/{approval.id}/approve/"),
        ("post", f"{base}/approvals/{approval.id}/reject/"),
        ("get", f"{base}/memory/"),
        ("post", f"{base}/memory/"),
        ("get", f"{base}/memory/export/"),
        ("patch", f"{base}/memory/{mem.id}/"),
        ("delete", f"{base}/memory/{mem.id}/"),
        ("get", f"{base}/notes/"),
        ("post", f"{base}/notes/"),
        ("patch", f"{base}/notes/{note.id}/"),
        ("delete", f"{base}/notes/{note.id}/"),
        ("get", f"{base}/reminders/"),
        ("patch", f"{base}/reminders/{rem.id}/"),
        ("delete", f"{base}/reminders/{rem.id}/"),
        ("get", f"{base}/digest/"),
        ("patch", f"{base}/digest/"),
    ]:
        assert getattr(client, method)(url).status_code == 404, (method, url)

    # Bob's object ids under Alice's own workspace are not found either.
    mine = f"/api/workspaces/{ws.id}"
    assert client.post(f"{mine}/approvals/{approval.id}/approve/").status_code == 404
    assert client.delete(f"{mine}/memory/{mem.id}/").status_code == 404
    assert client.delete(f"{mine}/notes/{note.id}/").status_code == 404
    assert client.get(f"{mine}/memory/export/").json()["memories"] == []
    approval.refresh_from_db()
    assert approval.status == "pending"
    assert MemoryItem.objects.filter(pk=mem.id).exists()

    # The agent's read tools only see the caller's own data.
    events = ask(client, ws, '[tool:search_notes {"query": "Bob"}]')
    assert next(d for n, d in events if n == "tool")["result"] == "No matching notes."
    assert uuid.UUID(str(note.id))


def test_reminders_become_due_and_digest_is_built_once(client, ws, alice) -> None:
    Reminder.objects.create(
        workspace=ws, user=alice, text="Pay rent", due_at=timezone.now() - timedelta(minutes=1)
    )
    assert task_services.mark_due() == 1
    assert Reminder.objects.get().status == "due"

    res = client.patch(
        f"/api/workspaces/{ws.id}/digest/",
        {"enabled": True, "hour": 0, "timezone": "Asia/Dhaka"},
        format="json",
    )
    assert res.json()["setting"]["enabled"] is True
    assert task_services.run_due_digests() == 1
    assert task_services.run_due_digests() == 0  # once per local day
    digest = Digest.objects.get()
    assert digest.content["reminders"][0]["text"] == "Pay rent"
    assert client.get(f"/api/workspaces/{ws.id}/digest/").json()["latest"]["content"]
    assert DigestSetting.objects.get().last_sent_on is not None

    bad = client.patch(f"/api/workspaces/{ws.id}/digest/", {"timezone": "Mars/Base"})
    assert bad.status_code == 400
