import hashlib

from ai_gateway.base import CompletionRequest, CompletionResult


class MockProvider:
    """Deterministic provider for tests and dev: same input -> same output and token counts."""

    name = "mock"

    def complete(self, request: CompletionRequest) -> CompletionResult:
        digest = hashlib.sha256(f"{request.model}\n{request.prompt}".encode()).hexdigest()[:12]
        text = f"[mock:{digest}] {request.prompt[: request.max_tokens * 4]}"
        return CompletionResult(
            provider=self.name,
            model=request.model,
            text=text,
            input_tokens=len(request.prompt.split()),
            output_tokens=len(text.split()),
        )
