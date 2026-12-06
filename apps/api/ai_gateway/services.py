from __future__ import annotations

from collections.abc import Iterator

from django.conf import settings

from .base import CompletionRequest, CompletionResult, Provider, StreamChunk
from .providers.mock import MockProvider
from .router import Route


def provider_for(route: Route) -> Provider:
    if route.spec.is_mock:
        return MockProvider()
    if not settings.AI_ALLOW_LIVE_CALLS:
        raise RuntimeError("Live AI calls are disabled")
    from .providers.litellm_provider import LiteLLMProvider

    return LiteLLMProvider(route.spec.provider, route.api_key or "")


def get_provider(name: str | None = None) -> Provider:
    """Context-free provider lookup (dev endpoint, tests). Live providers need a Route."""
    name = name or settings.AI_DEFAULT_PROVIDER
    if name == "mock":
        return MockProvider()
    raise ValueError(f"Provider {name!r} is not available")


def complete(request: CompletionRequest, provider: str | None = None) -> CompletionResult:
    return get_provider(provider).complete(request)


def stream(route: Route, request: CompletionRequest) -> Iterator[StreamChunk]:
    return provider_for(route).stream(request)
