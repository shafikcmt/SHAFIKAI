"""LiteLLM adapter: one interface for OpenAI, Anthropic, Gemini, Ollama and more.

Only used when AI_ALLOW_LIVE_CALLS is true. litellm is imported lazily so tests and the mock
path never load it.
"""

from collections.abc import Iterator

from .base import CompletionRequest, CompletionResult, Provider, ProviderError, StreamChunk


class LiteLLMProvider(Provider):
    name = "litellm"

    def __init__(self, provider_label: str) -> None:
        # provider_label is the upstream vendor (openai, anthropic, gemini, ollama) for records.
        self.provider_label = provider_label

    def _kwargs(self, request: CompletionRequest) -> dict:
        kwargs: dict = {
            "model": request.model,
            "messages": [{"role": m.role, "content": m.content} for m in request.messages],
            "max_tokens": request.max_tokens,
        }
        if request.api_key:
            kwargs["api_key"] = request.api_key
        return kwargs

    def complete(self, request: CompletionRequest) -> CompletionResult:
        import litellm

        try:
            response = litellm.completion(**self._kwargs(request))
        except Exception as exc:  # litellm raises many provider-specific types
            raise ProviderError(_safe_message(exc)) from exc
        usage = response.get("usage") or {}
        return CompletionResult(
            provider=self.provider_label,
            model=request.model,
            content=response["choices"][0]["message"]["content"] or "",
            input_tokens=int(usage.get("prompt_tokens") or 0),
            output_tokens=int(usage.get("completion_tokens") or 0),
        )

    def stream(self, request: CompletionRequest) -> Iterator[StreamChunk]:
        import litellm

        parts: list[str] = []
        usage: dict = {}
        try:
            for chunk in litellm.completion(
                **self._kwargs(request), stream=True, stream_options={"include_usage": True}
            ):
                delta = chunk["choices"][0]["delta"].get("content") if chunk["choices"] else None
                if delta:
                    parts.append(delta)
                    yield StreamChunk(delta=delta)
                if chunk.get("usage"):
                    usage = dict(chunk["usage"])
        except Exception as exc:
            raise ProviderError(_safe_message(exc)) from exc
        content = "".join(parts)
        yield StreamChunk(
            result=CompletionResult(
                provider=self.provider_label,
                model=request.model,
                content=content,
                input_tokens=int(usage.get("prompt_tokens") or 0),
                output_tokens=int(usage.get("completion_tokens") or 0),
            )
        )


def _safe_message(exc: Exception) -> str:
    # Never echo the raw exception: it can include request details. Map common cases.
    name = type(exc).__name__.lower()
    if "auth" in name:
        return "The AI provider rejected the API key."
    if "ratelimit" in name:
        return "The AI provider is rate limiting requests. Try again shortly."
    if "timeout" in name:
        return "The AI provider took too long to answer."
    return "The AI provider returned an error."
