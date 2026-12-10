import io
import json
from datetime import UTC, datetime

import pytest
from django.core.files.uploadedfile import SimpleUploadedFile
from rest_framework.test import APIClient

from agents.models import AgentRun, Approval
from conversations.models import Conversation
from knowledge import services as knowledge
from knowledge.extract import ExtractError, chunk_text, extract_text, kind_for
from knowledge.models import Chunk, Document
from memory.models import Note
from skills import services as skill_services
from skills.models import SampleReply, Skill, SkillTemplate
from usage.models import Plan, UsageEvent
from workspaces.models import Membership, Role, Workspace

# Agent nodes run on a LangGraph worker thread with its own DB connection.
pytestmark = pytest.mark.django_db(transaction=True, serialized_rollback=True)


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


@pytest.fixture
def bob(make_user):
    return make_user(email="bob@example.com", name="Bob")


def parse_sse(chunks) -> list[tuple[str, dict]]:
    out = []
    for block in b"".join(chunks).decode().strip().split("\n\n"):
        lines = dict(line.split(": ", 1) for line in block.splitlines())
        out.append((lines["event"], json.loads(lines["data"])))
    return out


def new_skill(client, ws, **extra):
    body = {
        "name": "Supplier check",
        "triggers": ["check supplier", "Check Supplier"],
        "steps": "1. Search notes for the supplier.\n2. Reply with a summary.",
        "allowed_tools": ["search_notes", "save_note"],
        **extra,
    }
    return client.post(f"/api/workspaces/{ws.id}/skills/", body, format="json")


def upload(client, ws, name: str, data: bytes):
    return client.post(
        f"/api/workspaces/{ws.id}/knowledge/",
        {"file": SimpleUploadedFile(name, data)},
        format="multipart",
    )


# --- skills ----------------------------------------------------------------------------------


def test_create_skill_cleans_triggers_and_checks_tools(client, ws) -> None:
    res = new_skill(client, ws)
    assert res.status_code == 201, res.content
    assert res.json()["triggers"] == ["check supplier"]
    bad = new_skill(client, ws, allowed_tools=["run_shell"])
    assert bad.status_code == 400
    assert "Unknown tools" in str(bad.json())
    short = new_skill(client, ws, triggers=["a"])
    assert short.status_code == 400


def test_skill_limit_per_plan(client, ws) -> None:
    Plan.objects.filter(is_default=True).update(max_skills=1)
    assert new_skill(client, ws).status_code == 201
    res = new_skill(client, ws, name="Second")
    assert res.status_code == 403
    assert res.json()["code"] == "plan_limit"


def test_trigger_phrase_uses_skill_and_limits_tools(client, ws) -> None:
    new_skill(client, ws, allowed_tools=["search_notes"])
    chat = client.post(f"/api/workspaces/{ws.id}/conversations/", {}, format="json").json()
    res = client.post(
        f"/api/workspaces/{ws.id}/conversations/{chat['id']}/messages/",
        {"content": 'Please CHECK SUPPLIER now [tool:save_note {"title": "x"}]'},
        format="json",
    )
    events = parse_sse(res.streaming_content)
    assert events[0][1]["skill"] == "Supplier check"
    # save_note is not an allowed tool, so the model is not even offered it.
    assert not [e for e in events if e[0] == "tool"]
    assert not Approval.objects.exists()
    assert AgentRun.objects.get().skill_name == "Supplier check"
    done = [d for e, d in events if e == "done"][0]
    assert done["message"]["skill"] == "Supplier check"


def test_skill_write_tool_still_needs_approval(client, ws) -> None:
    new_skill(client, ws)
    chat = client.post(f"/api/workspaces/{ws.id}/conversations/", {}, format="json").json()
    res = client.post(
        f"/api/workspaces/{ws.id}/conversations/{chat['id']}/messages/",
        {"content": 'check supplier [tool:save_note {"title": "Rahman Textiles"}]'},
        format="json",
    )
    events = parse_sse(res.streaming_content)
    tool = [d for e, d in events if e == "tool"][0]
    assert tool["status"] == "needs_approval"
    assert Approval.objects.get().status == Approval.Status.PENDING
    assert not Note.objects.exists()


def test_test_run_changes_nothing(client, ws) -> None:
    skill = new_skill(client, ws).json()
    res = client.post(
        f"/api/workspaces/{ws.id}/skills/{skill['id']}/test-run/",
        {"input": '[tool:search_notes {"query": "x"}] [tool:save_note {"title": "Draft"}]'},
        format="json",
    )
    assert res.status_code == 200, res.content
    body = res.json()
    statuses = {e["tool"]: e["status"] for e in body["log"]}
    assert statuses == {"search_notes": "done", "save_note": "would_ask_approval"}
    assert body["status"] == AgentRun.Status.COMPLETE
    assert not Note.objects.exists()
    assert not Approval.objects.exists()
    # A test run still checks the budget and records usage (CLAUDE.md rule 6).
    assert UsageEvent.objects.filter(purpose="skill_test").count() == 2


def test_templates_copy_into_workspace(client, ws) -> None:
    templates = client.get(f"/api/workspaces/{ws.id}/skill-templates/").json()
    assert {t["name"] for t in templates} >= {"Morning check-in", "Research and save"}
    hidden = SkillTemplate.objects.create(name="Draft", steps="x", published=False)
    assert (
        client.post(f"/api/workspaces/{ws.id}/skill-templates/{hidden.id}/copy/").status_code == 404
    )
    res = client.post(f"/api/workspaces/{ws.id}/skill-templates/{templates[0]['id']}/copy/")
    assert res.status_code == 201
    assert Skill.objects.for_workspace(ws).get().template_id is not None


def test_scheduled_skill_runs_once_a_day(client, ws, alice) -> None:
    skill = new_skill(client, ws, schedule_hour=8, timezone="Asia/Dhaka").json()
    before = datetime(2026, 12, 10, 1, 0, tzinfo=UTC)  # 07:00 in Dhaka
    after = datetime(2026, 12, 10, 3, 0, tzinfo=UTC)  # 09:00 in Dhaka
    assert skill_services.run_due_skills(before) == 0
    assert skill_services.run_due_skills(after) == 1
    assert skill_services.run_due_skills(after) == 0
    convo = Conversation.objects.get(user=alice)
    assert convo.title.startswith("Supplier check")
    run = AgentRun.objects.get(conversation=convo)
    assert run.skill_name == "Supplier check"
    assert run.status == AgentRun.Status.COMPLETE
    assert Skill.objects.get(pk=skill["id"]).last_run_on is not None


def test_scheduled_skill_skips_removed_member(client, ws, alice, bob) -> None:
    bob_ws = Workspace.objects.get(memberships__user=bob)
    Skill.objects.create(workspace=bob_ws, created_by=alice, name="Old", steps="x", schedule_hour=0)
    assert skill_services.run_due_skills(datetime(2026, 12, 10, 12, tzinfo=UTC)) == 0
    assert not Conversation.objects.filter(workspace=bob_ws).exists()


def test_viewer_cannot_change_skills(api, ws, make_user) -> None:
    viewer = make_user(email="viewer@example.com", name="Vee")
    Membership.objects.create(workspace=ws, user=viewer, role=Role.VIEWER)
    api.force_authenticate(viewer)
    assert api.get(f"/api/workspaces/{ws.id}/skills/").status_code == 200
    assert new_skill(api, ws).status_code == 403
    assert upload(api, ws, "a.txt", b"hello world").status_code == 403


def test_skills_never_leak_across_workspaces(client, ws, api, bob) -> None:
    skill = new_skill(client, ws).json()
    bob_ws = Workspace.objects.get(memberships__user=bob)
    other = APIClient()
    other.force_authenticate(bob)
    for url in [
        f"/api/workspaces/{ws.id}/skills/",
        f"/api/workspaces/{ws.id}/skills/{skill['id']}/",
        f"/api/workspaces/{ws.id}/knowledge/",
        f"/api/workspaces/{ws.id}/samples/",
    ]:
        assert other.get(url).status_code == 404
    # Using bob's own workspace id does not reach alice's skill either.
    assert other.get(f"/api/workspaces/{bob_ws.id}/skills/{skill['id']}/").status_code == 404
    assert (
        other.post(f"/api/workspaces/{bob_ws.id}/skills/{skill['id']}/test-run/").status_code == 404
    )
    # A trigger phrase in bob's workspace does not start alice's skill.
    from skills.prompt import match_skill

    assert match_skill(bob_ws, "check supplier") is None


# --- teach by example ------------------------------------------------------------------------


def test_sample_replies_are_private_and_used_in_prompt(client, ws, alice, bob) -> None:
    res = client.post(
        f"/api/workspaces/{ws.id}/samples/",
        {"situation": "Buyer asks for shipment date", "reply": "Dear Sir, shipment is on track."},
        format="json",
    )
    assert res.status_code == 201
    from agents import services as agent_services

    persona = agent_services.persona_for(ws, alice)
    prompt = agent_services.system_prompt(
        persona=persona, user=alice, query="buyer asks shipment date"
    )
    assert "shipment is on track" in prompt.content
    Membership.objects.create(workspace=ws, user=bob, role=Role.MEMBER)
    other = APIClient()
    other.force_authenticate(bob)
    assert other.get(f"/api/workspaces/{ws.id}/samples/").json() == []
    sample_id = res.json()["id"]
    assert other.delete(f"/api/workspaces/{ws.id}/samples/{sample_id}/").status_code == 404
    assert SampleReply.objects.count() == 1


# --- knowledge base --------------------------------------------------------------------------


def _docx(text: str) -> bytes:
    import docx

    document = docx.Document()
    document.add_paragraph(text)
    buf = io.BytesIO()
    document.save(buf)
    return buf.getvalue()


def _xlsx() -> bytes:
    from openpyxl import Workbook

    wb = Workbook()
    wb.active.append(["Item", "Price"])
    wb.active.append(["Cotton yarn", 410])
    buf = io.BytesIO()
    wb.save(buf)
    return buf.getvalue()


def _pdf() -> bytes:
    from pypdf import PdfWriter

    writer = PdfWriter()
    writer.add_blank_page(width=200, height=200)
    buf = io.BytesIO()
    writer.write(buf)
    return buf.getvalue()


def test_extract_each_kind() -> None:
    assert "Payment terms" in extract_text("docx", _docx("Payment terms: 60 days"))
    assert "Cotton yarn | 410" in extract_text("xlsx", _xlsx())
    assert extract_text("txt", "বাংলা text".encode()) == "বাংলা text"
    with pytest.raises(ExtractError, match="No text"):
        extract_text("pdf", _pdf())  # blank page: no text layer


def test_extract_rejects_bad_files() -> None:
    with pytest.raises(ExtractError):
        kind_for("virus.exe")
    with pytest.raises(ExtractError, match="not a valid PDF"):
        extract_text("pdf", b"MZ fake")
    with pytest.raises(ExtractError, match="not a valid Word"):
        extract_text("docx", b"%PDF-1.4")
    with pytest.raises(ExtractError, match="UTF-8"):
        extract_text("txt", b"\xff\xfe\xfa")


def test_chunking_keeps_order_and_size() -> None:
    text = "\n".join(f"Paragraph {i} " + "word " * 40 for i in range(30))
    chunks = chunk_text(text)
    assert len(chunks) > 3
    assert all(len(c) <= 1100 for c in chunks)
    assert chunks[0].startswith("Paragraph 0")
    assert len(chunk_text("x" * 5000)) >= 5


def test_upload_search_and_delete(client, ws, alice) -> None:
    res = upload(client, ws, "terms.docx", _docx("Rahman Textiles payment terms are 60 days."))
    assert res.status_code == 201, res.content
    doc = res.json()
    assert doc["kind"] == "docx" and doc["chunk_count"] == 1
    found = knowledge.search(workspace=ws, query="Rahman payment terms")
    assert found and found[0].document.title == "terms.docx"
    persona_prompt = client.get(f"/api/workspaces/{ws.id}/knowledge/").json()
    assert [d["title"] for d in persona_prompt] == ["terms.docx"]
    # The agent tool finds it too.
    chat = client.post(f"/api/workspaces/{ws.id}/conversations/", {}, format="json").json()
    sse = client.post(
        f"/api/workspaces/{ws.id}/conversations/{chat['id']}/messages/",
        {"content": '[tool:search_knowledge {"query": "payment terms"}]'},
        format="json",
    )
    tool = [d for e, d in parse_sse(sse.streaming_content) if e == "tool"][0]
    assert tool["status"] == "done" and "60 days" in tool["result"]
    assert client.delete(f"/api/workspaces/{ws.id}/knowledge/{doc['id']}/").status_code == 204
    assert not Chunk.objects.exists()


def test_upload_errors(client, ws, settings) -> None:
    res = upload(client, ws, "app.exe", b"MZ")
    assert res.status_code == 400 and res.json()["code"] == "unreadable"
    settings.KNOWLEDGE_MAX_UPLOAD_MB = 0
    assert upload(client, ws, "a.txt", b"hello").status_code == 400


def test_document_limit_per_plan(client, ws) -> None:
    Plan.objects.filter(is_default=True).update(max_documents=1)
    assert upload(client, ws, "a.txt", b"first file").status_code == 201
    res = upload(client, ws, "b.txt", b"second file")
    assert res.status_code == 403 and res.json()["code"] == "plan_limit"
    assert Document.objects.count() == 1


def test_documents_never_leak_across_workspaces(client, ws, bob) -> None:
    doc = upload(client, ws, "secret.txt", b"Alice factory margin is 12 percent").json()
    bob_ws = Workspace.objects.get(memberships__user=bob)
    assert knowledge.search(workspace=bob_ws, query="factory margin") == []
    other = APIClient()
    other.force_authenticate(bob)
    assert other.delete(f"/api/workspaces/{bob_ws.id}/knowledge/{doc['id']}/").status_code == 404
    assert other.delete(f"/api/workspaces/{ws.id}/knowledge/{doc['id']}/").status_code == 404
    assert Document.objects.count() == 1
