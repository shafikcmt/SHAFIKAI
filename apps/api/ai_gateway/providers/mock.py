"""Deterministic provider for tests and local development. Never calls the network."""

import hashlib

from .base import CompletionRequest, CompletionResult, Provider


def _count_tokens(text: str) -> int:
    # A stable, cheap approximation: whitespace-separated words, at least 1 for non-empty text.
    return len(text.split()) if text.strip() else 0


class MockProvider(Provider):
    name = "mock"

    def complete(self, request: CompletionRequest) -> CompletionResult:
        prompt = "\n".join(f"{m.role}:{m.content}" for m in request.messages)
        digest = hashlib.sha256(f"{request.model}\n{prompt}".encode()).hexdigest()[:12]
        last_user = next((m.content for m in reversed(request.messages) if m.role == "user"), "")
        words = f"[mock:{digest}] {last_user}".split()[: request.max_tokens]
        content = " ".join(words)
        return CompletionResult(
            provider=self.name,
            model=request.model,
            content=content,
            input_tokens=sum(_count_tokens(m.content) for m in request.messages),
            output_tokens=_count_tokens(content),
        )
