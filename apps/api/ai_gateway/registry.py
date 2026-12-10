from django.conf import settings
from django.core.exceptions import ImproperlyConfigured

from .providers import MockProvider, Provider


def get_provider(name: str | None = None) -> Provider:
    """Return the configured provider. Live providers arrive in M2 behind AI_ALLOW_LIVE_CALLS."""
    name = name or settings.AI_DEFAULT_PROVIDER
    if name == "mock":
        return MockProvider()
    raise ImproperlyConfigured(f"AI provider '{name}' is not available yet.")
