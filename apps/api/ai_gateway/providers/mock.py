"""Deterministic provider for tests and local development. Never calls the network."""

import hashlib
from collections.abc import Iterator

from .base import CompletionRequest, CompletionResult, Provider, ProviderError, StreamChunk


def _count_tokens(text: str) -> int:
    # A stable, cheap approximation: whitespace-separated words, at least 1 for non-empty text.
    return len(text.split()) if text.strip() else 0


class MockProvider(Provider):
    name = "mock"

    def complete(self, request: CompletionRequest) -> CompletionResult:
        prompt = "\n".join(f"{m.role}:{m.content}" for m in request.messages)
        digest = hashlib.sha256(f"{request.model}\n{prompt}".encode()).hexdigest()[:12]
        last_user = next((m.content for m in reversed(request.messages) if m.role == "user"), "")
        if last_user.strip() == "[mock:error]":
            raise ProviderError("The mock provider was asked to fail.")
        words = f"[mock:{digest}] {last_user}".split()[: request.max_tokens]
        content = " ".join(words)
        return CompletionResult(
            provider=self.name,
            model=request.model,
            content=content,
            input_tokens=sum(_count_tokens(m.content) for m in request.messages),
            output_tokens=_count_tokens(content),
        )

    def stream(self, request: CompletionRequest) -> Iterator[StreamChunk]:
        result = self.complete(request)
        words = result.content.split(" ")
        for i, word in enumerate(words):
            yield StreamChunk(delta=word if i == 0 else f" {word}")
        yield StreamChunk(result=result)
