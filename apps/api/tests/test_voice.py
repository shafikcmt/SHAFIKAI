import httpx
import pytest
from django.core.files.uploadedfile import SimpleUploadedFile
from rest_framework.test import APIClient

from usage.models import Plan
from voice.models import VoiceUsage
from workspaces.models import Membership, Role, Workspace

pytestmark = pytest.mark.django_db

WEBM = b"\x1a\x45\xdf\xa3" + b"\x00" * 2000


@pytest.fixture
def alice(make_user):
    return make_user(email="alice@example.com", name="Alice")


@pytest.fixture
def ws(alice) -> Workspace:
    return Workspace.objects.get(memberships__user=alice)


@pytest.fixture
def client(api: APIClient, alice) -> APIClient:
    api.force_authenticate(alice)
    return api


def say(client, ws, audio=WEBM, duration_ms=4200, language="bn"):
    return client.post(
        f"/api/workspaces/{ws.id}/voice/transcribe/",
        {
            "audio": SimpleUploadedFile("clip.webm", audio, content_type="audio/webm"),
            "duration_ms": duration_ms,
            "language": language,
        },
        format="multipart",
    )


def test_transcribe_with_mock_and_meter_seconds(client, ws) -> None:
    res = say(client, ws)
    assert res.status_code == 200, res.content
    assert res.json()["text"].startswith("[mock transcript bn")
    assert res.json()["seconds"] == 5
    usage = VoiceUsage.objects.get()
    assert usage.seconds == 5 and usage.backend == "mock" and usage.workspace == ws
    status = client.get(f"/api/workspaces/{ws.id}/voice/").json()
    assert status["used_seconds"] == 5 and status["limit_minutes"] == 30
    assert status["available"] is True


def test_audio_is_checked_by_content_not_name(client, ws) -> None:
    res = say(client, ws, audio=b"MZ\x90\x00 not audio" * 10)
    assert res.status_code == 400 and res.json()["code"] == "voice_error"
    assert not VoiceUsage.objects.exists()


def test_long_or_large_recordings_are_refused(client, ws, settings) -> None:
    assert say(client, ws, duration_ms=120_000).status_code == 400
    settings.VOICE_MAX_BYTES = 1000
    assert say(client, ws).status_code == 400
    assert not VoiceUsage.objects.exists()


def test_monthly_voice_limit(client, ws) -> None:
    Plan.objects.filter(is_default=True).update(monthly_voice_minutes=1)
    assert say(client, ws, duration_ms=50_000).status_code == 200
    res = say(client, ws, duration_ms=20_000)
    assert res.status_code == 403 and res.json()["code"] == "plan_limit"
    assert VoiceUsage.objects.count() == 1


def test_groq_backend_charges_measured_length(client, ws, settings, monkeypatch) -> None:
    settings.VOICE_STT_BACKEND = "groq"
    settings.GROQ_API_KEY = "gsk_test_only"  # test-only value
    seen: list[httpx.Request] = []

    def handler(request: httpx.Request) -> httpx.Response:
        seen.append(request)
        return httpx.Response(200, json={"text": " আমার মিটিং কখন? ", "duration": 9.4})

    monkeypatch.setattr(
        "voice.backends.http_client", lambda: httpx.Client(transport=httpx.MockTransport(handler))
    )
    res = say(client, ws, duration_ms=3000)
    assert res.status_code == 200
    assert res.json() == {"text": "আমার মিটিং কখন?", "seconds": 10}
    request = seen[0]
    assert request.url.host == "api.groq.com"
    assert request.headers["Authorization"] == "Bearer gsk_test_only"
    assert b'name="language"\r\n\r\nbn' in request.content
    assert b"whisper-large-v3-turbo" in request.content


def test_backend_without_key_is_unavailable(client, ws, settings) -> None:
    settings.VOICE_STT_BACKEND = "groq"
    settings.GROQ_API_KEY = None
    assert client.get(f"/api/workspaces/{ws.id}/voice/").json()["available"] is False
    res = say(client, ws)
    assert res.status_code == 400 and "not set up" in res.json()["detail"]


def test_who_can_use_voice(api, ws, make_user) -> None:
    viewer = make_user(email="v@example.com", name="V")
    Membership.objects.create(workspace=ws, user=viewer, role=Role.VIEWER)
    api.force_authenticate(viewer)
    assert say(api, ws).status_code == 403
    stranger = make_user(email="eve@example.com", name="Eve")
    api.force_authenticate(stranger)
    assert say(api, ws).status_code == 404
    assert api.get(f"/api/workspaces/{ws.id}/voice/").status_code == 404
