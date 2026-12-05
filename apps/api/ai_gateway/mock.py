import hashlib

from .base import CompletionRequest, CompletionResult, Provider


def count_tokens(text: str) -> int:
    """Deterministic stand-in tokenizer: whitespace-separated words."""
    return len(text.split())


class MockProvider(Provider):
    name = "mock"

    def complete(self, request: CompletionRequest) -> CompletionResult:
        digest = hashlib.sha256(f"{request.model}\n{request.prompt}".encode()).hexdigest()[:12]
        text = f"[mock:{digest}] You said: {request.prompt}"
        return CompletionResult(
            text=text,
            provider=self.name,
            model=request.model,
            input_tokens=count_tokens(request.prompt),
            output_tokens=count_tokens(text),
        )
