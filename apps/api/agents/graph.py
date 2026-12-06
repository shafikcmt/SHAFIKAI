"""LangGraph runtime: plan -> (tool | approval | end), bounded by step and token caps."""

from __future__ import annotations

from typing import TypedDict

from langgraph.graph import END, StateGraph

from .planner import Context, Planner
from .tools import TOOLS


class State(TypedDict, total=False):
    ctx: Context
    steps: int
    tokens: int
    max_steps: int
    max_tokens: int
    outcome: str  # completed | waiting_approval | capped
    final: str
    pending: dict
    action: dict


def build_graph(planner: Planner, workspace, user):
    def plan(state: State) -> State:
        if state["steps"] >= state["max_steps"]:
            return {"outcome": "capped", "final": "I stopped: step limit reached for this run."}
        if state["tokens"] >= state["max_tokens"]:
            return {"outcome": "capped", "final": "I stopped: cost limit reached for this run."}
        action = planner.next_action(state["ctx"])
        update: State = {"steps": state["steps"] + 1, "tokens": state["tokens"] + action.tokens}
        if action.type == "final":
            update.update(outcome="completed", final=action.text)
        else:
            update["action"] = {"tool": action.tool, "args": action.args}
        return update

    def route(state: State) -> str:
        if state.get("outcome"):
            return "end"
        tool = TOOLS[state["action"]["tool"]]
        return "approval" if tool.needs_approval else "tool"

    def run_tool(state: State) -> State:
        act = state["action"]
        result = TOOLS[act["tool"]].handler(workspace, user, act["args"])
        ctx = state["ctx"]
        ctx.observations.append({"tool": act["tool"], "result": result})
        return {"ctx": ctx, "action": {}}

    def request_approval(state: State) -> State:
        # Deliberately does NOT execute the tool: a human must approve it first.
        tool = TOOLS[state["action"]["tool"]]
        if tool.validate is not None:
            try:  # reject malformed/forbidden requests BEFORE asking a human to approve them
                state["action"]["args"] = tool.validate(state["action"]["args"])
            except ValueError:
                return {
                    "outcome": "completed",
                    "final": "I can't do that: it isn't an allowed action.",
                }
        return {
            "outcome": "waiting_approval",
            "pending": state["action"],
            "final": "I need your approval before I can do that.",
        }

    g = StateGraph(State)
    g.add_node("plan", plan)
    g.add_node("tool", run_tool)
    g.add_node("approval", request_approval)
    g.set_entry_point("plan")
    g.add_conditional_edges("plan", route, {"tool": "tool", "approval": "approval", "end": END})
    g.add_edge("tool", "plan")
    g.add_edge("approval", END)
    return g.compile()
