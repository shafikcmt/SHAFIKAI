"""Deterministic provider for tests and local development. Never calls the network.

Tool calling: when tools are offered and the last user message contains
`[tool:NAME {"json": "args"}]`, the mock asks for that tool. After tool results arrive it
answers with a short summary of them. This lets tests drive the agent without a real model.
"""

import hashlib
import json
import re
from collections.abc import Iterator

from .base import (
    CompletionRequest,
    CompletionResult,
    Provider,
    ProviderError,
    StreamChunk,
    ToolCall,
)

TOOL_PATTERN = re.compile(r"\[tool:(?P<name>[a-z_]+)\s*(?P<args>\{.*?\})?\]")


def _count_tokens(text: str) -> int:
    # A stable, cheap approximation: whitespace-separated words, at least 1 for non-empty text.
    return len(text.split()) if text.strip() else 0


def _tool_calls(request: CompletionRequest, last_user: str) -> tuple[ToolCall, ...]:
    offered = {t.name for t in request.tools}
    calls = []
    for i, match in enumerate(TOOL_PATTERN.finditer(last_user)):
        if match.group("name") not in offered:
            continue
        try:
            args = json.loads(match.group("args") or "{}")
        except json.JSONDecodeError:
            args = {}
        calls.append(ToolCall(id=f"call_{i}", name=match.group("name"), arguments=args))
    return tuple(calls)


class MockProvider(Provider):
    name = "mock"

    def complete(self, request: CompletionRequest) -> CompletionResult:
        prompt = "\n".join(f"{m.role}:{m.content}" for m in request.messages)
        digest = hashlib.sha256(f"{request.model}\n{prompt}".encode()).hexdigest()[:12]
        last = request.messages[-1] if request.messages else None
        last_user = next((m.content for m in reversed(request.messages) if m.role == "user"), "")
        if last_user.strip() == "[mock:error]":
            raise ProviderError("The mock provider was asked to fail.")
        input_tokens = sum(_count_tokens(m.content) for m in request.messages)

        calls = _tool_calls(request, last_user) if last and last.role == "user" else ()
        if calls:
            return CompletionResult(
                provider=self.name,
                model=request.model,
                content="",
                input_tokens=input_tokens,
                output_tokens=len(calls) * 5,
                tool_calls=calls,
            )
        if last and last.role == "tool":
            results = [m.content for m in request.messages if m.role == "tool"]
            text = f"[mock:{digest}] Done. " + " | ".join(results[-3:])
        else:
            text = f"[mock:{digest}] {last_user}"
        content = " ".join(text.split()[: request.max_tokens])
        return CompletionResult(
            provider=self.name,
            model=request.model,
            content=content,
            input_tokens=input_tokens,
            output_tokens=_count_tokens(content),
        )

    def stream(self, request: CompletionRequest) -> Iterator[StreamChunk]:
        result = self.complete(request)
        if result.content:
            for i, word in enumerate(result.content.split(" ")):
                yield StreamChunk(delta=word if i == 0 else f" {word}")
        yield StreamChunk(result=result)
