from math import ceil

from django.conf import settings
from django.db import transaction
from django.db.models import Sum
from django.utils import timezone

from usage.services import PlanLimitReached, plan_for
from workspaces.models import Workspace

from . import backends
from .models import VoiceUsage

# Audio containers browsers record in. Checked by magic bytes, not by the name or type sent.
SIGNATURES = (
    (b"\x1a\x45\xdf\xa3", "audio/webm", "voice.webm"),
    (b"OggS", "audio/ogg", "voice.ogg"),
    (b"RIFF", "audio/wav", "voice.wav"),
)


def detect(audio: bytes) -> tuple[str, str]:
    for magic, mime, filename in SIGNATURES:
        if audio.startswith(magic):
            return mime, filename
    if audio[4:8] == b"ftyp":
        return "audio/mp4", "voice.m4a"
    raise backends.VoiceError("This recording format is not supported.")


def used_seconds(workspace: Workspace) -> int:
    month = timezone.now().replace(day=1, hour=0, minute=0, second=0, microsecond=0)
    total = (
        VoiceUsage.objects.for_workspace(workspace)
        .filter(created_at__gte=month)
        .aggregate(s=Sum("seconds"))["s"]
    )
    return int(total or 0)


def status(workspace: Workspace) -> dict:
    plan = plan_for(workspace)
    return {
        "available": backends.available(),
        "backend": backends.name(),
        "max_seconds": settings.VOICE_MAX_SECONDS,
        "used_seconds": used_seconds(workspace),
        "limit_minutes": plan.monthly_voice_minutes if plan else 0,
    }


def transcribe(
    *, workspace: Workspace, user, audio: bytes, duration_ms: int, language: str = ""
) -> dict:
    """Check the allowance, transcribe, record the seconds. The audio is not kept."""
    if not audio:
        raise backends.VoiceError("The recording is empty.")
    if len(audio) > settings.VOICE_MAX_BYTES:
        raise backends.VoiceError("The recording is too long.")
    mime, filename = detect(audio)
    claimed = max(1, ceil(duration_ms / 1000))
    if claimed > settings.VOICE_MAX_SECONDS + 2:
        raise backends.VoiceError(
            f"Recordings can be at most {settings.VOICE_MAX_SECONDS} seconds."
        )
    plan = plan_for(workspace)
    limit = (plan.monthly_voice_minutes if plan else 0) * 60
    if used_seconds(workspace) + claimed > limit:
        raise PlanLimitReached(
            "You have used this month's voice minutes for your plan. "
            "They reset on the 1st, or you can upgrade your plan."
        )
    result = backends.transcribe(audio, filename=filename, mime=mime, language=language)
    # Charge what the backend measured when it says more than the browser did.
    seconds = max(claimed, ceil(result.seconds or 0))
    with transaction.atomic():
        VoiceUsage.objects.create(
            workspace=workspace,
            user=user,
            seconds=seconds,
            backend=backends.name(),
            language=language,
        )
    return {"text": result.text, "seconds": seconds}
