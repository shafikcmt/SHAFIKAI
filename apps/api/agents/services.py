from zoneinfo import ZoneInfo, ZoneInfoNotFoundError

from django.db import transaction
from django.utils import timezone

from ai_gateway.providers import Message
from audit.services import record
from knowledge import services as knowledge
from memory import services as memory
from skills import prompt as skill_prompt
from skills.models import Skill
from workspaces.models import Workspace

from .models import Approval, Persona
from .tools import TOOLS, ToolContext, ToolError

PERSONALITY = {
    Persona.Personality.FRIENDLY: "Warm and friendly, but get to the point.",
    Persona.Personality.PROFESSIONAL: "Polite, clear and professional.",
    Persona.Personality.CONCISE: "Short and direct. Use as few words as possible.",
}
LANGUAGE = {
    Persona.Language.AUTO: "Reply in the language the user writes in (Bangla or English).",
    Persona.Language.EN: "Reply in English.",
    Persona.Language.BN: "Reply in Bangla.",
}


def persona_for(workspace: Workspace, user) -> Persona:
    persona, _ = Persona.objects.get_or_create(workspace=workspace, user=user)
    return persona


def local_now(persona: Persona):
    """Now, in the user's time zone (UTC if the stored zone is unknown)."""
    try:
        zone = ZoneInfo(persona.time_zone)
    except (ZoneInfoNotFoundError, ValueError):
        zone = ZoneInfo("UTC")
    return timezone.now().astimezone(zone)


def system_prompt(*, persona: Persona, user, query: str, skill: Skill | None = None) -> Message:
    lines = [
        f"You are {persona.name}, the personal assistant of {user.first_name or 'the user'}.",
        PERSONALITY[persona.personality],
        LANGUAGE[persona.language],
        f"The user's local time is {local_now(persona).isoformat(timespec='minutes')} "
        f"({persona.time_zone}). Say times in this zone and include its offset when a tool "
        "needs a date and time.",
        "Use tools when they help. Tools that save or change anything only run after the user "
        "approves them, so say what you asked for instead of claiming it is done.",
        "When the user shares a lasting fact or preference, offer to remember it with the "
        "`remember` tool.",
    ]
    if persona.instructions:
        lines.append(f"User's instructions for you: {persona.instructions}")
    if knowledge.has_documents(persona.workspace):
        lines.append(
            "The workspace has uploaded documents. Use `search_knowledge` to answer from them "
            "and name the document you used."
        )
    if skill is not None:
        lines += skill_prompt.skill_lines(skill)
    lines += skill_prompt.sample_lines(persona.workspace, user, query)
    memories = memory.recall(workspace=persona.workspace, user=user, query=query)
    if memories:
        lines.append("What you remember about the user:")
        lines += [f"- {m.content}" for m in memories]
    return Message(role="system", content="\n".join(lines))


class ApprovalError(Exception):
    pass


def decide(*, approval_id, workspace: Workspace, user, approve: bool, request=None) -> Approval:
    """Approve (and run) or reject a pending tool call. Safe against double clicks."""
    with transaction.atomic():
        approval = (
            Approval.objects.for_workspace(workspace)
            .select_for_update()
            .filter(pk=approval_id, user=user)
            .first()
        )
        if approval is None:
            raise Approval.DoesNotExist
        if approval.status != Approval.Status.PENDING:
            return approval
        approval.decided_at = timezone.now()
        if not approve:
            approval.status = Approval.Status.REJECTED
            approval.result = "Rejected by the user."
        else:
            tool = TOOLS.get(approval.tool)
            try:
                if tool is None:
                    raise ToolError("This tool no longer exists.")
                args, _ = tool.validate(approval.arguments)
                approval.result = tool.execute(ToolContext(workspace=workspace, user=user), args)
                approval.status = Approval.Status.EXECUTED
            except ToolError as exc:
                approval.result = str(exc)
                approval.status = Approval.Status.FAILED
        approval.save(update_fields=["status", "result", "decided_at", "updated_at"])
    record(
        f"agent.approval.{approval.status}",
        request=request,
        workspace=workspace,
        tool=approval.tool,
        approval=str(approval.pk),
    )
    return approval
