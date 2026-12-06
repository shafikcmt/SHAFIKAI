from django.conf import settings

from .base import CompletionRequest, CompletionResult, Provider
from .providers.mock import MockProvider


def get_provider(name: str | None = None) -> Provider:
    name = name or settings.AI_DEFAULT_PROVIDER
    if name == "mock":
        return MockProvider()
    # Live providers (LiteLLM) arrive in M2, gated by AI_ALLOW_LIVE_CALLS.
    raise ValueError(f"Provider {name!r} is not available")


def complete(request: CompletionRequest, provider: str | None = None) -> CompletionResult:
    # M2 adds: budget check before, usage event after.
    return get_provider(provider).complete(request)
