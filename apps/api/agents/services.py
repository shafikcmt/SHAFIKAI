from __future__ import annotations

from django.conf import settings
from django.db import transaction
from django.utils import timezone

from ai_gateway.base import CompletionRequest  # noqa: F401
from ai_gateway.router import Route
from ai_gateway.services import provider_for
from audit.services import record
from conversations.models import Conversation, Message
from conversations.streaming import estimate_tokens
from memory import services as memory
from usage.services import reserve, settle

from .graph import build_graph
from .models import AgentRun, Approval, ApprovalStatus, Persona, RunStatus
from .planner import Context, LLMPlanner, MockPlanner
from .tools import TOOLS


def get_persona(workspace) -> Persona:
    persona, _ = Persona.objects.get_or_create(workspace=workspace)
    return persona


def _planner(route: Route):
    if route.spec.is_mock:
        return MockPlanner()
    return LLMPlanner(provider_for(route), route.spec.id)


def run_agent(
    *, workspace, user, conversation: Conversation, content: str, route: Route
) -> AgentRun:
    """One agent turn. Raises usage.LimitExceeded BEFORE any work if the budget is exhausted."""
    reservation = reserve(workspace, settings.AGENT_MAX_TOKENS, route.key_source)
    persona = get_persona(workspace)
    run = AgentRun.objects.create(
        workspace=workspace,
        conversation=conversation,
        user=user,
        max_steps=settings.AGENT_MAX_STEPS,
        max_tokens=settings.AGENT_MAX_TOKENS,
    )
    Message.objects.create(conversation=conversation, role="user", content=content)
    if conversation.title == "New chat":
        conversation.title = content[:60]
        conversation.save(update_fields=["title"])

    status, tokens = RunStatus.FAILED, 0
    final = "Something went wrong while running the agent."
    try:
        memories = [m.content for m in memory.search(workspace, content, settings.MEMORY_TOP_K)]
        ctx = Context(content, persona.name, persona.language, persona.personality, memories)
        graph = build_graph(_planner(route), workspace, user)
        state = graph.invoke(
            {
                "ctx": ctx,
                "steps": 0,
                "tokens": 0,
                "max_steps": run.max_steps,
                "max_tokens": run.max_tokens,
            }
        )
        tokens, final = state["tokens"], state["final"]
        run.steps = state["steps"]
        status = RunStatus(state["outcome"])
        if state["outcome"] == "waiting_approval":
            pending = state["pending"]
            Approval.objects.create(
                workspace=workspace,
                run=run,
                tool=pending["tool"],
                risk=TOOLS[pending["tool"]].risk,
                args=pending["args"],
            )
            final = f"{final} ({pending['tool']}: {pending['args']})"
    finally:
        run.status, run.tokens = status, tokens
        run.save(update_fields=["status", "tokens", "steps", "updated_at"])
        Message.objects.create(
            conversation=conversation,
            role="assistant",
            content=final,
            status="complete" if status != RunStatus.FAILED else "error",
            provider=route.spec.provider,
            model=route.spec.id,
        )
        settle(
            reservation,
            workspace=workspace,
            user=user,
            conversation_id=conversation.id,
            provider=route.spec.provider,
            model=route.spec.id,
            key_source=route.key_source,
            input_tokens=estimate_tokens(content),
            output_tokens=max(0, tokens),
            status="ok" if status != RunStatus.FAILED else "error",
        )
    return run


class DeviceApprovalRequired(Exception):
    """Device actions must be approved on a registered PC, not in the web app or a chat."""


@transaction.atomic
def decide(approval: Approval, *, approve: bool, user, request=None) -> Approval:
    locked = Approval.objects.select_for_update().get(pk=approval.pk)
    if locked.status != ApprovalStatus.PENDING:
        return locked  # idempotent: a decision is final
    run = locked.run
    if approve and locked.risk == "device":
        raise DeviceApprovalRequired
    if approve:
        try:
            locked.result = TOOLS[locked.tool].handler(locked.workspace, user, locked.args)
            locked.status = ApprovalStatus.EXECUTED
            message = f"Done: {locked.tool} {locked.args}"
        except Exception:
            locked.status = ApprovalStatus.FAILED
            message = f"I could not complete {locked.tool}."
    else:
        locked.status = ApprovalStatus.REJECTED
        message = f"Cancelled: {locked.tool} was not run."
    locked.decided_by, locked.decided_at = user, timezone.now()
    locked.save()
    run.status = RunStatus.COMPLETED
    run.save(update_fields=["status", "updated_at"])
    Message.objects.create(conversation=run.conversation, role="assistant", content=message)
    record(
        "agent.approval_decided",
        request=request,
        actor=user,
        workspace=locked.workspace,
        tool=locked.tool,
        decision=locked.status,
    )
    return locked


@transaction.atomic
def device_decide(approval: Approval, *, approve: bool, device, request=None) -> Approval:
    """Approve/reject a device action FROM the registered PC. Approving does not execute anything
    on the server: it only releases the action to that PC, which reports the outcome."""
    locked = Approval.objects.select_for_update().get(pk=approval.pk)
    if locked.status != ApprovalStatus.PENDING:
        return locked
    locked.decided_by, locked.decided_at = device.user, timezone.now()
    if approve:
        locked.status = ApprovalStatus.APPROVED
        locked.save()
    else:
        locked.status = ApprovalStatus.REJECTED
        locked.save()
        _finish(locked, f"Cancelled: {locked.tool} was not run.")
    record(
        "agent.approval_decided",
        request=request,
        actor=device.user,
        workspace=locked.workspace,
        tool=locked.tool,
        decision=locked.status,
        device=str(device.pk),
    )
    return locked


@transaction.atomic
def device_report(approval: Approval, *, ok: bool, device, request=None) -> Approval:
    """The PC reports whether it ran an approved action."""
    locked = Approval.objects.select_for_update().get(pk=approval.pk)
    if locked.status != ApprovalStatus.APPROVED:
        return locked
    locked.status = ApprovalStatus.EXECUTED if ok else ApprovalStatus.FAILED
    locked.result = {"ok": ok, "device": str(device.pk)}
    locked.save()
    a = locked.args
    _finish(
        locked,
        f"Done on your PC: {a.get('action')} {a.get('target')}"
        if ok
        else f"Your PC could not complete {a.get('action')} {a.get('target')}.",
    )
    record(
        "device.action_reported",
        request=request,
        actor=device.user,
        workspace=locked.workspace,
        tool=locked.tool,
        ok=ok,
        device=str(device.pk),
    )
    return locked


def _finish(approval: Approval, message: str) -> None:
    run = approval.run
    run.status = RunStatus.COMPLETED
    run.save(update_fields=["status", "updated_at"])
    Message.objects.create(conversation=run.conversation, role="assistant", content=message)
