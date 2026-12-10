from django.conf import settings
from rest_framework import serializers
from rest_framework.decorators import api_view, parser_classes, throttle_classes
from rest_framework.parsers import MultiPartParser
from rest_framework.request import Request
from rest_framework.response import Response
from rest_framework.throttling import UserRateThrottle

from usage.services import PlanLimitReached
from workspaces.permissions import require_membership, require_writer

from . import backends, services


class VoiceThrottle(UserRateThrottle):
    scope = "voice"


class TranscribeInput(serializers.Serializer):
    audio = serializers.FileField()
    duration_ms = serializers.IntegerField(min_value=0, max_value=600_000)
    language = serializers.ChoiceField(choices=["", "en", "bn"], default="")


@api_view(["GET"])
def status_view(request: Request, workspace_id) -> Response:
    membership = require_membership(request, workspace_id)
    return Response(services.status(membership.workspace))


@api_view(["POST"])
@parser_classes([MultiPartParser])
@throttle_classes([VoiceThrottle])
def transcribe(request: Request, workspace_id) -> Response:
    membership = require_writer(request, workspace_id)
    data = TranscribeInput(data=request.data)
    data.is_valid(raise_exception=True)
    upload = data.validated_data["audio"]
    if upload.size > settings.VOICE_MAX_BYTES:
        return Response({"detail": "The recording is too long.", "code": "too_large"}, status=400)
    try:
        result = services.transcribe(
            workspace=membership.workspace,
            user=request.user,
            audio=upload.read(),
            duration_ms=data.validated_data["duration_ms"],
            language=data.validated_data["language"],
        )
    except PlanLimitReached as exc:
        return Response({"detail": str(exc), "code": "plan_limit"}, status=403)
    except backends.VoiceError as exc:
        return Response({"detail": str(exc), "code": "voice_error"}, status=400)
    return Response(result)
