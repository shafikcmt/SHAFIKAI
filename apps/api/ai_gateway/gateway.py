from django.conf import settings

from .base import Provider
from .mock import MockProvider


def get_provider() -> Provider:
    """M0 supports the mock provider only. Live providers arrive in M2 behind env flags."""
    if settings.AI_DEFAULT_PROVIDER != "mock":
        raise RuntimeError("Only the mock provider is available in M0")
    return MockProvider()
