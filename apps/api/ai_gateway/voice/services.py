"""Voice gateway. Same rules as chat: no silent fallback from BYOK/free to platform-paid."""

from __future__ import annotations

from dataclasses import dataclass

from django.conf import settings

from ai_gateway import crypto
from ai_gateway.models import ProviderCredential
from usage.models import KeySource

from .base import STTProvider, TTSProvider
from .mock import MockVoiceProvider


class VoiceRoutingError(Exception):
    pass


@dataclass(frozen=True)
class VoiceRoute:
    provider: STTProvider | TTSProvider
    key_source: str


def resolve(workspace) -> VoiceRoute:
    if settings.VOICE_PROVIDER == "mock":
        return VoiceRoute(MockVoiceProvider(), KeySource.PLATFORM)
    if not settings.AI_ALLOW_LIVE_CALLS:
        raise VoiceRoutingError("Live AI calls are disabled on this server.")
    if settings.VOICE_PROVIDER != "openai":
        raise VoiceRoutingError("Unknown voice provider.")
    from .openai_voice import OpenAIVoiceProvider

    cred = ProviderCredential.objects.filter(workspace=workspace, provider="openai").first()
    if cred is not None:
        return VoiceRoute(OpenAIVoiceProvider(crypto.decrypt(cred.encrypted_key)), KeySource.BYOK)
    if not settings.OPENAI_API_KEY:
        raise VoiceRoutingError("Voice is not configured on the server.")
    return VoiceRoute(OpenAIVoiceProvider(settings.OPENAI_API_KEY), KeySource.PLATFORM)
