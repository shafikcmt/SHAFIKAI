"""Planners pick the next action: MockPlanner is deterministic, LLMPlanner is live."""

from __future__ import annotations

import json
import re
from dataclasses import dataclass, field
from typing import Protocol

from ai_gateway.base import CompletionRequest, Provider

from .tools import TOOLS


@dataclass
class Context:
    prompt: str
    persona_name: str
    language: str
    personality: str
    memories: list[str]
    observations: list[dict] = field(default_factory=list)


@dataclass
class Action:
    type: str  # "tool" | "final"
    tool: str = ""
    args: dict = field(default_factory=dict)
    text: str = ""
    tokens: int = 0


class Planner(Protocol):
    def next_action(self, ctx: Context) -> Action: ...


def _words(s: str) -> int:
    return max(1, len(s.split()))


class MockPlanner:
    RULES = [
        (re.compile(r"^\s*remind me to (.+)$", re.I | re.S), "reminder_create", "text"),
        (re.compile(r"^\s*remember that (.+)$", re.I | re.S), "memory_propose", "content"),
        (re.compile(r"^\s*search(?: for)? (.+)$", re.I | re.S), "web_search", "query"),
        (re.compile(r"^\s*note: (.+)$", re.I | re.S), "note_create", "body"),
        (re.compile(r"^\s*recall (.+)$", re.I | re.S), "memory_search", "query"),
    ]
    DEVICE_RULES = [
        (re.compile(r"^\s*open (notepad|calculator)\s*$", re.I), "open_app"),
        (re.compile(r"^\s*media (\w+)\s*$", re.I), "media"),
    ]

    def next_action(self, ctx: Context) -> Action:
        if not ctx.observations:
            for rx, kind in self.DEVICE_RULES:
                if m := rx.match(ctx.prompt):
                    args = {"action": kind, "target": m.group(1).lower()}
                    return Action("tool", "device_action", args, tokens=_words(ctx.prompt))
            for rx, tool, arg in self.RULES:
                if m := rx.match(ctx.prompt):
                    args = {arg: m.group(1).strip()}
                    if tool == "note_create":
                        args["title"] = args["body"][:40]
                    return Action("tool", tool, args, tokens=_words(ctx.prompt))
        lines = [f"[{ctx.persona_name}|{ctx.language}]"]
        if ctx.memories:
            lines.append("Memories: " + "; ".join(ctx.memories))
        for obs in ctx.observations:
            lines.append(f"{obs['tool']}: {json.dumps(obs['result'], ensure_ascii=False)}")
        if not ctx.observations:
            lines.append(f"You said: {ctx.prompt}")
        text = " ".join(lines)
        return Action("final", text=text, tokens=_words(text))


class LLMPlanner:
    """Asks a model for one JSON action per step. Unparseable output becomes the final answer."""

    def __init__(self, provider: Provider, model: str):
        self.provider, self.model = provider, model

    def _prompt(self, ctx: Context) -> str:
        tools = "\n".join(f"- {t.name}: {t.description}" for t in TOOLS.values())
        history = "\n".join(f"{o['tool']} -> {json.dumps(o['result'])}" for o in ctx.observations)
        return (
            f"You are {ctx.persona_name}. Personality: {ctx.personality or 'helpful'}. "
            f"Reply language: {'Bangla' if ctx.language == 'bn' else 'English'}.\n"
            f"Known memories: {ctx.memories}\nTools:\n{tools}\n"
            f"Tool results so far:\n{history or '(none)'}\n"
            'Respond ONLY with JSON: {"tool": "<name>", "args": {...}} or {"final": "<answer>"}.\n'
            f"User: {ctx.prompt}"
        )

    def next_action(self, ctx: Context) -> Action:
        res = self.provider.complete(CompletionRequest(self.model, self._prompt(ctx), 400))
        tokens = res.input_tokens + res.output_tokens
        try:
            data = json.loads(res.text)
        except ValueError:
            return Action("final", text=res.text, tokens=tokens)
        if isinstance(data, dict) and data.get("tool") in TOOLS:
            return Action("tool", data["tool"], dict(data.get("args") or {}), tokens=tokens)
        final = data.get("final") if isinstance(data, dict) else None
        return Action("final", text=str(final or res.text), tokens=tokens)
