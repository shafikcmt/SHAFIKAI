from __future__ import annotations

from collections.abc import Iterator

from ai_gateway.base import CompletionRequest, CompletionResult, StreamChunk
from ai_gateway.registry import MODELS


def _litellm():
    try:
        import litellm  # optional dependency, imported lazily
    except ImportError as exc:  # pragma: no cover
        raise RuntimeError("litellm is not installed (pip install litellm)") from exc
    return litellm


class LiteLLMProvider:
    """Adapter over LiteLLM. Only constructed when live calls are enabled."""

    def __init__(self, provider: str, api_key: str):
        self.name = provider
        self._key = api_key

    def _kwargs(self, request: CompletionRequest) -> dict:
        spec = MODELS[request.model]
        return {
            "model": f"{spec.provider}/{spec.litellm_name}",
            "messages": [{"role": "user", "content": request.prompt}],
            "max_tokens": request.max_tokens,
            "api_key": self._key,
        }

    def complete(self, request: CompletionRequest) -> CompletionResult:
        resp = _litellm().completion(**self._kwargs(request))
        usage = resp.usage
        return CompletionResult(
            provider=self.name,
            model=request.model,
            text=resp.choices[0].message.content or "",
            input_tokens=usage.prompt_tokens,
            output_tokens=usage.completion_tokens,
        )

    def stream(self, request: CompletionRequest) -> Iterator[StreamChunk]:
        parts = []
        for chunk in _litellm().completion(
            **self._kwargs(request), stream=True, stream_options={"include_usage": True}
        ):
            if chunk.choices and chunk.choices[0].delta.content:
                parts.append(chunk.choices[0].delta.content)
                yield StreamChunk(text=chunk.choices[0].delta.content)
            usage = getattr(chunk, "usage", None)
            if usage:
                yield StreamChunk(
                    final=True,
                    input_tokens=usage.prompt_tokens,
                    output_tokens=usage.completion_tokens,
                )
                return
        # Provider sent no usage: estimate rather than record zero.
        text = "".join(parts)
        yield StreamChunk(
            final=True,
            input_tokens=len(request.prompt.split()),
            output_tokens=len(text.split()),
        )
