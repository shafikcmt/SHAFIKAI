from agents.models import AgentRun

from .models import Message


def finish_run(run: AgentRun, reply: Message, state: dict, streamed: str) -> None:
    """Store the final state of an agent run on the run and its reply message."""
    status = state.get("status") or AgentRun.Status.ERROR
    if status == AgentRun.Status.RUNNING:  # the client went away mid-run
        status = AgentRun.Status.CANCELLED
    if state.get("waiting") and status == AgentRun.Status.COMPLETE:
        status = AgentRun.Status.WAITING
    run.status = status
    run.steps = state.get("steps", 0)
    run.cost_micros = state.get("cost", 0)
    run.tokens = state.get("tokens", 0)
    run.stop_reason = (state.get("stop_reason") or "")[:200]
    run.save()
    reply.content = state.get("final") or streamed
    if status == AgentRun.Status.ERROR:
        reply.status, reply.error = Message.Status.ERROR, run.stop_reason or "The run failed."
    elif status == AgentRun.Status.CANCELLED:
        reply.status = Message.Status.CANCELLED
    else:
        reply.status = Message.Status.COMPLETE
        if status == AgentRun.Status.STOPPED and not reply.content:
            reply.content = run.stop_reason
    reply.save(update_fields=["content", "status", "error", "updated_at"])
