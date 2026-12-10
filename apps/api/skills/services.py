"""Skills: create (within plan limits), test runs and scheduled runs."""

from datetime import datetime
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError

from django.db import transaction
from django.utils import timezone

from agents import services as agent_services
from agents.models import AgentRun
from agents.runtime import build_graph, stream_run
from ai_gateway import services as gateway
from ai_gateway.providers import Message as PromptMessage
from audit.services import record
from conversations.models import Conversation, Message
from conversations.services import finish_run
from memory.embeddings import embed
from usage.services import check_count_limit
from workspaces.models import Role, Workspace
from workspaces.services import membership_for

from .models import SampleReply, Skill, SkillTemplate


def create_skill(*, workspace: Workspace, user, **fields) -> Skill:
    """Create a skill if the plan allows another one. Raises PlanLimitReached."""
    with transaction.atomic():
        Workspace.objects.select_for_update().get(pk=workspace.pk)
        check_count_limit(
            workspace,
            field="max_skills",
            current=Skill.objects.for_workspace(workspace).count(),
            label="skills",
        )
        return Skill.objects.create(workspace=workspace, created_by=user, **fields)


def copy_template(*, workspace: Workspace, user, template: SkillTemplate) -> Skill:
    return create_skill(
        workspace=workspace,
        user=user,
        name=template.name,
        description=template.description,
        triggers=list(template.triggers),
        steps=template.steps,
        allowed_tools=list(template.allowed_tools),
        template=template,
    )


def save_sample(*, workspace: Workspace, user, situation: str, reply: str) -> SampleReply:
    return SampleReply.objects.create(
        workspace=workspace,
        user=user,
        situation=situation,
        reply=reply,
        embedding=embed(f"{situation}\n{reply}"),
    )


def _skill_input(skill: Skill, text: str) -> str:
    text = text.strip()
    return f"Run the skill “{skill.name}”." + (f"\n{text}" if text else "")


def dry_run(*, skill: Skill, user, text: str = "") -> dict:
    """Run the skill without changing anything: read tools run, other tools only report what
    they would ask the user to approve. Uses the normal budget checks and usage records."""
    workspace = skill.workspace
    model = gateway.default_model(workspace)
    if model is None:
        return {"status": "error", "reply": "", "log": [], "stop_reason": "No AI model is set up."}
    content = _skill_input(skill, text)
    persona = agent_services.persona_for(workspace, user)
    prompt = [
        agent_services.system_prompt(persona=persona, user=user, query=content, skill=skill),
        PromptMessage(role="user", content=content),
    ]
    log: list = []
    graph = build_graph(
        workspace=workspace,
        user=user,
        model=model,
        run=None,
        first_call=None,
        is_cancelled=lambda: False,
        tool_names=frozenset(skill.allowed_tools),
        dry_run=True,
        log=log,
        purpose="skill_test",
    )
    state: dict = {}
    streamed: list[str] = []
    for kind, item in stream_run(graph, prompt):
        if kind == "state":
            state = item
        elif item["type"] == "delta":
            streamed.append(item["text"])
    status = state.get("status") or AgentRun.Status.ERROR
    reply = state.get("final") or "".join(streamed) or state.get("stop_reason") or ""
    return {
        "status": status,
        "reply": reply,
        "log": log,
        "stop_reason": state.get("stop_reason") or "",
    }


def run_scheduled(skill: Skill, user) -> Conversation:
    """Run a skill on its schedule into a new chat. Write tools create Approvals as usual."""
    workspace = skill.workspace
    model = gateway.default_model(workspace)
    content = _skill_input(skill, "")
    conversation = Conversation.objects.create(
        workspace=workspace, user=user, title=f"{skill.name} ({timezone.localdate():%d %b})"
    )
    Message.objects.create(
        workspace=workspace, conversation=conversation, role=Message.Role.USER, content=content
    )
    run = AgentRun.objects.create(
        workspace=workspace, user=user, conversation=conversation, skill_name=skill.name
    )
    reply = Message.objects.create(
        workspace=workspace,
        conversation=conversation,
        role=Message.Role.ASSISTANT,
        status=Message.Status.STREAMING,
        model_key=model.key if model else "",
        agent_run=run,
    )
    if model is None:
        finish_run(run, reply, {"status": AgentRun.Status.ERROR, "stop_reason": "No model."}, "")
        return conversation
    persona = agent_services.persona_for(workspace, user)
    prompt = [
        agent_services.system_prompt(persona=persona, user=user, query=content, skill=skill),
        PromptMessage(role="user", content=content),
    ]
    graph = build_graph(
        workspace=workspace,
        user=user,
        model=model,
        run=run,
        first_call=None,
        is_cancelled=lambda: False,
        tool_names=frozenset(skill.allowed_tools),
        purpose="skill",
    )
    state: dict = {}
    streamed: list[str] = []
    try:
        for kind, item in stream_run(graph, prompt):
            if kind == "state":
                state = item
            elif item["type"] == "delta":
                streamed.append(item["text"])
    finally:
        finish_run(run, reply, state, "".join(streamed))
    record("skill.scheduled_run", actor=user, workspace=workspace, skill=str(skill.pk))
    return conversation


def _zone(name: str) -> ZoneInfo:
    try:
        return ZoneInfo(name)
    except (ZoneInfoNotFoundError, ValueError):
        return ZoneInfo("UTC")


def run_due_skills(now: datetime | None = None) -> int:
    """Run each scheduled skill once a day, after its local hour, as the user who made it."""
    now = now or timezone.now()
    ran = 0
    due = Skill.objects.filter(enabled=True, schedule_hour__isnull=False).select_related(
        "workspace", "created_by"
    )
    for skill in due:
        local = now.astimezone(_zone(skill.timezone))
        if local.hour < skill.schedule_hour or skill.last_run_on == local.date():
            continue
        user = skill.created_by
        # Only run for someone who can still write in this workspace.
        membership = membership_for(user, skill.workspace_id) if user else None
        with transaction.atomic():
            locked = Skill.objects.select_for_update().get(pk=skill.pk)
            if locked.last_run_on == local.date():
                continue
            locked.last_run_on = local.date()
            locked.save(update_fields=["last_run_on", "updated_at"])
        if membership is None or membership.role == Role.VIEWER:
            continue
        run_scheduled(skill, user)
        ran += 1
    return ran
