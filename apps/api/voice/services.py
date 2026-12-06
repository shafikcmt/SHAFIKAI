from __future__ import annotations

import math

from django.conf import settings
from django.db import transaction
from django.db.models import Sum
from django.utils import timezone

from usage.models import KeySource

from .models import VoiceEvent


class VoiceLimitExceeded(Exception):
    pass


def _month_start():
    return timezone.now().replace(day=1, hour=0, minute=0, second=0, microsecond=0)


def limit_seconds(workspace) -> int:
    from billing.models import Plan

    plan = Plan.objects.filter(code=workspace.plan).first()
    return (plan.voice_minutes_monthly if plan else 0) * 60


def used_seconds(workspace) -> int:
    """Platform-paid seconds this month. BYOK voice costs the platform nothing."""
    agg = VoiceEvent.objects.filter(
        workspace=workspace, key_source=KeySource.PLATFORM, created_at__gte=_month_start()
    ).aggregate(s=Sum("seconds"))
    return agg["s"] or 0


def summary(workspace) -> dict:
    return {
        "plan": workspace.plan,
        "used_seconds": used_seconds(workspace),
        "limit_seconds": limit_seconds(workspace),
    }


def billable_stt_seconds(declared: float, size_bytes: int) -> int:
    """Never trust the client: bill the larger of the declared length and a size-based minimum."""
    declared_s = min(max(1, math.ceil(declared)), settings.VOICE_MAX_CLIP_SECONDS)
    by_size = math.ceil(size_bytes / settings.VOICE_MAX_BYTES_PER_SECOND)
    return min(max(declared_s, by_size), settings.VOICE_MAX_CLIP_SECONDS)


def tts_seconds(text: str) -> int:
    return max(1, math.ceil(len(text) / settings.VOICE_TTS_CHARS_PER_SECOND))


@transaction.atomic
def check_and_reserve(workspace, seconds: int, key_source: str, user=None) -> VoiceEvent | None:
    """Budget check BEFORE the provider call, and a durable HOLD (a "held" event that already
    counts as used) so parallel requests cannot all pass the check. BYOK is not plan-limited."""
    if key_source == KeySource.BYOK:
        return None
    type(workspace).objects.select_for_update().get(pk=workspace.pk)
    if used_seconds(workspace) + seconds > limit_seconds(workspace):
        raise VoiceLimitExceeded(
            "Monthly voice minutes used up. Upgrade your plan or add your own key."
        )
    return VoiceEvent.objects.create(
        workspace=workspace,
        user=user,
        kind="hold",
        provider="",
        language="en",
        seconds=seconds,
        key_source=key_source,
        status="held",
    )


def record(workspace, user, kind, provider, language, seconds, key_source, status="ok", hold=None):
    """Final usage event. If a hold was taken it is converted in place (no double counting)."""
    if hold is not None:
        hold.kind, hold.provider, hold.language = kind, provider, language
        hold.seconds, hold.status = seconds, status
        hold.save()
        return hold
    return VoiceEvent.objects.create(
        workspace=workspace,
        user=user,
        kind=kind,
        provider=provider,
        language=language,
        seconds=seconds,
        key_source=key_source,
        status=status,
    )
