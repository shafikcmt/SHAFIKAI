import pytest
from django.test import override_settings

from agents.models import AgentRun, Approval, Persona
from agents.planner import Action, Context, LLMPlanner
from agents.tools import AUTO_RUN_RISKS, TOOLS
from memory.models import MemoryItem
from tasks.models import Note, Reminder
from usage.models import UsageEvent
from workspaces.models import Workspace

pytestmark = pytest.mark.django_db


@pytest.fixture
def ws(alice, api):
    api.force_authenticate(alice)
    return Workspace.objects.for_user(alice).get()


def run(api, ws, content, **extra):
    return api.post(f"/api/workspaces/{ws.id}/agent/runs/", {"content": content, **extra})


def test_plain_chat_run_uses_persona_and_records_usage(api, ws):
    base = f"/api/workspaces/{ws.id}/persona/"
    r = api.put(base, {"name": "Nora", "language": "bn", "personality": "warm"}, format="json")
    assert r.status_code == 200 and api.get(base).json()["name"] == "Nora"
    data = run(api, ws, "hello there").json()
    assert data["status"] == "completed" and data["reply"].startswith("[Nora|bn]")
    ev = UsageEvent.objects.get()
    assert ev.model == "mock-1" and ev.provider == "mock" and ev.output_tokens > 0


def test_read_tool_runs_without_approval(api, ws):
    data = run(api, ws, "search for bangla news").json()
    assert data["status"] == "completed" and data["approvals"] == []
    assert "web_search" in data["reply"] and "Result 1 for bangla news" in data["reply"]


def test_write_tool_creates_approval_and_does_not_execute(api, ws):
    data = run(api, ws, "remind me to call mom").json()
    assert data["status"] == "waiting_approval"
    assert Reminder.objects.count() == 0  # nothing happened yet
    (appr,) = data["approvals"]
    assert appr["tool"] == "reminder_create" and appr["status"] == "pending"

    base = f"/api/workspaces/{ws.id}/approvals/{appr['id']}/"
    r = api.post(base + "approve/")
    assert r.status_code == 200 and r.json()["status"] == "executed"
    assert Reminder.objects.get().text == "call mom"
    assert api.post(base + "approve/").json()["status"] == "executed"  # idempotent
    assert Reminder.objects.count() == 1
    assert AgentRun.objects.get().status == "completed"


def test_reject_does_not_execute(api, ws):
    appr = run(api, ws, "note: buy milk").json()["approvals"][0]
    r = api.post(f"/api/workspaces/{ws.id}/approvals/{appr['id']}/reject/")
    assert r.json()["status"] == "rejected" and Note.objects.count() == 0
    # a decided approval cannot be flipped
    assert (
        api.post(f"/api/workspaces/{ws.id}/approvals/{appr['id']}/approve/").json()["status"]
        == "rejected"
    )
    assert Note.objects.count() == 0


def test_tool_risk_policy_every_non_read_tool_needs_approval():
    for tool in TOOLS.values():
        assert tool.needs_approval == (tool.risk not in AUTO_RUN_RISKS)
    assert {t.risk for t in TOOLS.values() if not t.needs_approval} <= {"read", "propose"}
    assert TOOLS["reminder_create"].needs_approval and TOOLS["note_create"].needs_approval
    assert not TOOLS["web_search"].needs_approval


def test_memory_proposal_flow(api, ws):
    data = run(api, ws, "remember that I love mangoes").json()
    assert data["status"] == "completed" and data["approvals"] == []
    item = MemoryItem.objects.get()
    assert item.status == "proposed" and item.source == "agent"
    # proposed memories are not retrieved until the user accepts them
    assert "Memories:" not in run(api, ws, "what fruit do I love mangoes").json()["reply"]
    base = f"/api/workspaces/{ws.id}/memory/"
    assert api.post(f"{base}{item.id}/accept/").json()["status"] == "saved"
    assert "Memories: I love mangoes" in run(api, ws, "which fruit mangoes").json()["reply"]


def test_step_cap_stops_runaway_run(api, ws, monkeypatch):
    class Looper:
        def next_action(self, ctx):
            return Action("tool", "web_search", {"query": "x"}, tokens=1)

    monkeypatch.setattr("agents.services._planner", lambda route: Looper())
    with override_settings(AGENT_MAX_STEPS=3):
        data = run(api, ws, "loop").json()
    assert data["status"] == "capped" and data["steps"] == 3 and "step limit" in data["reply"]


def test_cost_cap_stops_run(api, ws, monkeypatch):
    class Hungry:
        def next_action(self, ctx):
            return Action("tool", "web_search", {"query": "x"}, tokens=700)

    monkeypatch.setattr("agents.services._planner", lambda route: Hungry())
    with override_settings(AGENT_MAX_TOKENS=1000, AGENT_MAX_STEPS=50):
        data = run(api, ws, "spend").json()
    assert data["status"] == "capped" and "cost limit" in data["reply"]
    assert UsageEvent.objects.get().output_tokens == 1400


def test_run_blocked_by_usage_limit_before_any_work(api, ws):
    limits = {
        "free": {"daily_tokens": 10, "monthly_tokens": 10, "daily_messages": 5},
        "starter": {},
        "pro": {},
    }
    with override_settings(PLAN_LIMITS=limits):
        r = run(api, ws, "hi")
    assert r.status_code == 429 and AgentRun.objects.count() == 0


def test_failed_run_still_settles_usage(api, ws, monkeypatch):
    class Boom:
        def next_action(self, ctx):
            raise RuntimeError("provider exploded")

    monkeypatch.setattr("agents.services._planner", lambda route: Boom())
    with pytest.raises(RuntimeError):
        run(api, ws, "hi")
    assert AgentRun.objects.get().status == "failed"
    assert UsageEvent.objects.get().status == "error"


def test_llm_planner_parses_json_tool_and_final():
    class Fake:
        def __init__(self, text):
            self.text = text

        def complete(self, req):
            from ai_gateway.base import CompletionResult

            return CompletionResult("fake", req.model, self.text, 5, 7)

    ctx = Context("hi", "Nora", "en", "", [])
    a = LLMPlanner(Fake('{"tool": "web_search", "args": {"query": "q"}}'), "m").next_action(ctx)
    assert (a.type, a.tool, a.args, a.tokens) == ("tool", "web_search", {"query": "q"}, 12)
    assert LLMPlanner(Fake('{"tool": "rm_rf", "args": {}}'), "m").next_action(ctx).type == "final"
    assert LLMPlanner(Fake("plain text"), "m").next_action(ctx).text == "plain text"
    assert LLMPlanner(Fake('{"final": "done"}'), "m").next_action(ctx).text == "done"


def test_persona_defaults_and_validation(api, ws):
    assert api.get(f"/api/workspaces/{ws.id}/persona/").json()["language"] == "en"
    bad = api.put(
        f"/api/workspaces/{ws.id}/persona/", {"name": "x", "language": "fr"}, format="json"
    )
    assert bad.status_code == 400
    assert Persona.objects.count() == 1


def test_approval_counts_in_db(api, ws):
    run(api, ws, "remind me to x")
    assert Approval.objects.filter(status="pending").count() == 1
