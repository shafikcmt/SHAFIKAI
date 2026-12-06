from django.conf import settings
from django.http import HttpResponse
from rest_framework import serializers
from rest_framework.parsers import FormParser, JSONParser, MultiPartParser
from rest_framework.response import Response
from rest_framework.views import APIView

from ai_gateway.voice.services import VoiceRoutingError, resolve
from workspaces.access import get_workspace

from . import services

ALLOWED_TYPES = ("audio/webm", "audio/ogg", "audio/wav", "audio/x-wav", "audio/mp4", "audio/mpeg")


class SpeakIn(serializers.Serializer):
    text = serializers.CharField(max_length=settings.VOICE_TTS_MAX_CHARS)
    language = serializers.ChoiceField(choices=settings.VOICE_LANGUAGES, default="en")


class TranscribeView(APIView):
    parser_classes = [MultiPartParser, FormParser]

    def post(self, request, ws):
        workspace = get_workspace(request, ws, write=True)
        audio = request.FILES.get("audio")
        language = request.data.get("language", "en")
        if audio is None:
            return Response({"detail": "No audio uploaded."}, status=400)
        if language not in settings.VOICE_LANGUAGES:
            return Response({"detail": "Unsupported language."}, status=400)
        content_type = (audio.content_type or "").split(";")[0].strip().lower()
        if content_type not in ALLOWED_TYPES:
            return Response({"detail": "Unsupported audio format."}, status=415)
        if audio.size > settings.VOICE_MAX_UPLOAD_BYTES:
            return Response({"detail": "Recording is too large."}, status=413)
        try:
            declared = float(request.data.get("duration", 0))
        except ValueError:
            return Response({"detail": "Invalid duration."}, status=400)
        seconds = services.billable_stt_seconds(declared, audio.size)
        try:
            route = resolve(workspace)
        except VoiceRoutingError as exc:
            return Response({"detail": str(exc)}, status=403)
        try:
            hold = services.check_and_reserve(workspace, seconds, route.key_source, request.user)
        except services.VoiceLimitExceeded as exc:
            return Response({"detail": str(exc), "code": "limit_exceeded"}, status=429)
        try:
            result = route.provider.transcribe(audio.read(), content_type, language)
        except Exception:
            services.record(
                workspace,
                request.user,
                "stt",
                route.provider.name,
                language,
                0,
                route.key_source,
                "error",
                hold=hold,
            )
            return Response({"detail": "Transcription failed. Please try again."}, status=502)
        services.record(
            workspace,
            request.user,
            "stt",
            result.provider,
            language,
            seconds,
            route.key_source,
            hold=hold,
        )
        return Response({"text": result.text, "language": language, "seconds": seconds})


class SpeakView(APIView):
    parser_classes = [JSONParser]

    def post(self, request, ws):
        workspace = get_workspace(request, ws, write=True)
        s = SpeakIn(data=request.data)
        s.is_valid(raise_exception=True)
        text, language = s.validated_data["text"], s.validated_data["language"]
        seconds = services.tts_seconds(text)
        try:
            route = resolve(workspace)
        except VoiceRoutingError as exc:
            return Response({"detail": str(exc)}, status=403)
        try:
            hold = services.check_and_reserve(workspace, seconds, route.key_source, request.user)
        except services.VoiceLimitExceeded as exc:
            return Response({"detail": str(exc), "code": "limit_exceeded"}, status=429)
        try:
            speech = route.provider.synthesize(text, language)
        except Exception:
            services.record(
                workspace,
                request.user,
                "tts",
                route.provider.name,
                language,
                0,
                route.key_source,
                "error",
                hold=hold,
            )
            return Response({"detail": "Speech generation failed. Please try again."}, status=502)
        services.record(
            workspace,
            request.user,
            "tts",
            speech.provider,
            language,
            seconds,
            route.key_source,
            hold=hold,
        )
        return HttpResponse(speech.audio, content_type=speech.content_type)


class VoiceUsageView(APIView):
    def get(self, request, ws):
        return Response(services.summary(get_workspace(request, ws)))
