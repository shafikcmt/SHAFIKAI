"""Personal Agent runtime (LangGraph).

Graph: agent ⇄ tools. The `agent` node makes one model call through `ai_gateway` (budget
reserved before, usage settled after) and streams text through LangGraph's custom stream. The
`tools` node runs read tools and turns every other tool call into an Approval. Each run is
capped by steps and by cost; hitting a cap stops the run with a clear reason.
"""

import functools
import threading
from collections.abc import Callable, Iterator
from typing import Any, TypedDict

from django.conf import settings
from django.db import connections
from langgraph.config import get_stream_writer
from langgraph.errors import GraphRecursionError
from langgraph.graph import END, START, StateGraph

from ai_gateway import services as gateway
from ai_gateway.models import AIModel
from ai_gateway.providers import Message
from usage.models import UsageEvent
from usage.services import LimitExceeded
from workspaces.models import Workspace

from .models import AgentRun, Approval
from .tools import READ, TOOLS, ToolContext, ToolError, specs


def _thread_safe_db(fn):
    """LangGraph runs streaming nodes on a worker thread, which gets its own DB connection.
    Close it when the node ends so connections are not leaked across requests."""

    @functools.wraps(fn)
    def wrapper(*args, **kwargs):
        try:
            return fn(*args, **kwargs)
        finally:
            if threading.current_thread() is not threading.main_thread():
                connections.close_all()

    return wrapper


class AgentState(TypedDict):
    messages: list[Message]
    pending: list[Any]
    steps: int
    cost: int
    tokens: int
    final: str
    status: str
    stop_reason: str
    waiting: bool


def build_graph(
    *,
    workspace: Workspace,
    user,
    model: AIModel,
    run: AgentRun | None,
    first_call: gateway.PreparedCall | None,
    is_cancelled: Callable[[], bool],
    tool_names: frozenset[str] | None = None,
    dry_run: bool = False,
    log: list | None = None,
    purpose: str = "agent",
):
    """`tool_names` limits the tools (a skill's allowed tools). `dry_run` is a skill test run:
    read tools run, every other tool only reports what it would ask the user to approve."""
    max_steps = settings.AGENT_MAX_STEPS
    max_cost = settings.AGENT_MAX_COST_MICROS
    ctx = ToolContext(workspace=workspace, user=user)
    first = {"call": first_call}
    tool_specs = specs(tool_names)
    entries = run.log if run is not None else (log if log is not None else [])

    def agent(state: AgentState) -> dict:
        write = get_stream_writer()
        stop: dict | None = None
        if state["steps"] >= max_steps:
            stop = _stop(f"Stopped after {max_steps} steps to keep this request small.")
        elif state["cost"] >= max_cost:
            stop = _stop("Stopped because this request reached its cost limit.")
        elif is_cancelled():
            stop = {"status": AgentRun.Status.CANCELLED, "pending": []}
        if stop is not None:
            if first["call"] is not None:
                gateway.release(first["call"])
                first["call"] = None
            return stop
        try:
            call = first["call"] or gateway.prepare(
                workspace=workspace,
                user=user,
                model=model,
                messages=tuple(state["messages"]),
                purpose=purpose,
                tools=tool_specs,
            )
        except (LimitExceeded, gateway.RouteError) as exc:
            return _stop(str(exc))
        first["call"] = None
        outcome = gateway.StreamOutcome()
        for delta in gateway.run(call, outcome, is_cancelled):
            write({"type": "delta", "text": delta})
        event = outcome.event
        update: dict = {
            "steps": state["steps"] + 1,
            "cost": state["cost"] + (event.cost_micros if event else 0),
            "tokens": state["tokens"] + (event.total_tokens if event else 0),
            "pending": [],
        }
        if outcome.outcome == UsageEvent.Outcome.ERROR:
            return {**update, "status": AgentRun.Status.ERROR, "stop_reason": outcome.error or ""}
        if outcome.outcome == UsageEvent.Outcome.CANCELLED:
            return {**update, "status": AgentRun.Status.CANCELLED, "final": outcome.content}
        if outcome.tool_calls:
            msg = Message(role="assistant", content=outcome.content, tool_calls=outcome.tool_calls)
            return {
                **update,
                "messages": [*state["messages"], msg],
                "pending": list(outcome.tool_calls),
            }
        return {**update, "final": outcome.content, "status": AgentRun.Status.COMPLETE}

    def tools(state: AgentState) -> dict:
        write = get_stream_writer()
        messages = list(state["messages"])
        waiting = state["waiting"]
        for call in state["pending"]:
            entry = {"tool": call.name, "arguments": call.arguments}
            tool = TOOLS.get(call.name)
            try:
                if tool is None:
                    raise ToolError(f"There is no tool called '{call.name}'.")
                if tool_names is not None and tool.name not in tool_names:
                    raise ToolError(f"The tool '{call.name}' is not allowed here.")
                args, summary = tool.validate(call.arguments)
                entry.update(risk=tool.risk, summary=summary)
                if tool.risk == READ:
                    result = tool.execute(ctx, args)
                    entry["status"] = "done"
                elif dry_run:
                    entry["status"] = "would_ask_approval"
                    result = (
                        f"Test run: would ask the user to approve: {summary}. Nothing was done."
                    )
                else:
                    approval = Approval.objects.create(
                        workspace=workspace,
                        user=user,
                        run=run,
                        tool=tool.name,
                        risk=tool.risk,
                        summary=summary[:300],
                        arguments=args,
                    )
                    waiting = True
                    entry.update(status="needs_approval", approval_id=str(approval.pk))
                    result = (
                        f"Asked the user to approve: {summary}. It runs only after they approve."
                    )
            except ToolError as exc:
                result = f"Tool error: {exc}"
                entry["status"] = "error"
            entry["result"] = result
            entries.append(entry)
            write({"type": "tool", **entry})
            messages.append(Message(role="tool", content=result, tool_call_id=call.id))
        return {"messages": messages, "pending": [], "waiting": waiting}

    def route(state: AgentState) -> str:
        return "tools" if state["pending"] else END

    graph = StateGraph(AgentState)
    graph.add_node("agent", _thread_safe_db(agent))
    graph.add_node("tools", _thread_safe_db(tools))
    graph.add_edge(START, "agent")
    graph.add_conditional_edges("agent", route, ["tools", END])
    graph.add_edge("tools", "agent")
    return graph.compile()


def _stop(reason: str) -> dict:
    return {"status": AgentRun.Status.STOPPED, "stop_reason": reason, "pending": []}


def stream_run(graph, messages: list[Message]) -> Iterator[tuple[str, Any]]:
    """Yield ("custom", event) while running and finally ("state", final_state)."""
    state: AgentState = {
        "messages": messages,
        "pending": [],
        "steps": 0,
        "cost": 0,
        "tokens": 0,
        "final": "",
        "status": AgentRun.Status.RUNNING,
        "stop_reason": "",
        "waiting": False,
    }
    limit = settings.AGENT_MAX_STEPS * 2 + 3
    try:
        for mode, chunk in graph.stream(
            state, {"recursion_limit": limit}, stream_mode=["custom", "values"]
        ):
            if mode == "custom":
                yield "custom", chunk
            else:
                state = chunk
    except GraphRecursionError:
        state = {**state, **_stop("Stopped because this request took too many steps.")}
    yield "state", state
