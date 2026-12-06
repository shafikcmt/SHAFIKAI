import io
import wave

import pytest
from django.core.files.uploadedfile import SimpleUploadedFile
from django.test import override_settings

from ai_gateway.models import ProviderCredential
from ai_gateway.voice.mock import MOCK_AUDIO_PREFIX, MockVoiceProvider
from ai_gateway.voice.openai_voice import OpenAIVoiceProvider
from billing.models import Plan
from voice import services
from voice.models import VoiceEvent
from workspaces.models import Membership, Workspace

pytestmark = pytest.mark.django_db


@pytest.fixture
def ws(alice, api):
    api.force_authenticate(alice)
    return Workspace.objects.for_user(alice).get()


def audio(text: bytes = b"hello", name="a.webm", ctype="audio/webm"):
    return SimpleUploadedFile(name, MOCK_AUDIO_PREFIX + text, content_type=ctype)


def transcribe(api, ws, file=None, **data):
    data = {"language": "en", "duration": "2", **data}
    return api.post(
        f"/api/workspaces/{ws.id}/voice/transcribe/",
        {"audio": file or audio(), **data},
        format="multipart",
    )


def speak(api, ws, text="hello", language="en"):
    return api.post(
        f"/api/workspaces/{ws.id}/voice/speak/", {"text": text, "language": language}, format="json"
    )


# ---------- adapters, English + Bangla ----------
def test_mock_stt_roundtrips_english_and_bangla():
    p = MockVoiceProvider()
    en = p.transcribe(MOCK_AUDIO_PREFIX + b"call mom tomorrow", "audio/webm", "en")
    bn = p.transcribe(
        MOCK_AUDIO_PREFIX + "আমাকে কাল মাকে ফোন করতে মনে করিয়ে দাও".encode(), "audio/webm", "bn"
    )
    assert en.text == "call mom tomorrow" and en.language == "en"
    assert bn.text == "আমাকে কাল মাকে ফোন করতে মনে করিয়ে দাও" and bn.language == "bn"


def test_mock_stt_is_deterministic_for_real_audio():
    p = MockVoiceProvider()
    a = p.transcribe(b"\x1aE\xdf\xa3 raw bytes", "audio/webm", "bn")
    assert a == p.transcribe(b"\x1aE\xdf\xa3 raw bytes", "audio/webm", "bn")
    assert a.text.startswith("[mock transcript:bn:")


def test_mock_tts_returns_playable_wav_for_both_languages():
    for lang, text in (("en", "good morning"), ("bn", "শুভ সকাল")):
        out = MockVoiceProvider().synthesize(text, lang)
        assert out.content_type == "audio/wav"
        with wave.open(io.BytesIO(out.audio)) as w:
            assert w.getframerate() == 8000 and w.getnframes() > 0
    assert MockVoiceProvider().synthesize("x", "en") == MockVoiceProvider().synthesize("x", "en")


# ---------- endpoints ----------
def test_transcribe_english_and_bangla_via_api(api, ws):
    assert transcribe(api, ws).json()["text"] == "hello"
    bn = transcribe(api, ws, audio("শুভ সকাল".encode()), language="bn").json()
    assert bn["text"] == "শুভ সকাল" and bn["language"] == "bn"


def test_speak_returns_audio_for_bangla(api, ws):
    r = speak(api, ws, "শুভ সকাল", "bn")
    assert r.status_code == 200 and r["Content-Type"] == "audio/wav" and r.content[:4] == b"RIFF"


def test_metering_records_seconds_provider_language_and_no_audio(api, ws):
    transcribe(api, ws, duration="7")
    speak(api, ws, "x" * 31)  # 31 chars -> 3s
    events = {e.kind: e for e in VoiceEvent.objects.all()}
    assert (events["stt"].seconds, events["stt"].provider, events["stt"].language) == (
        7,
        "mock",
        "en",
    )
    assert events["tts"].seconds == 3 and events["tts"].key_source == "platform"
    assert api.get(f"/api/workspaces/{ws.id}/voice/usage/").json() == {
        "plan": "free",
        "used_seconds": 10,
        "limit_seconds": 300,
    }
    assert not any(f.name in {"audio", "content"} for f in VoiceEvent._meta.get_fields())


def test_under_declared_duration_is_billed_by_size(api, ws):
    big = SimpleUploadedFile(
        "a.webm",
        MOCK_AUDIO_PREFIX + b"x" * (320_000 - len(MOCK_AUDIO_PREFIX)),
        content_type="audio/webm",
    )
    r = transcribe(api, ws, big, duration="1")
    assert r.json()["seconds"] == 10  # 320 KB / 32 KB/s, not the 1 s the client claimed


def test_clip_length_is_capped(api, ws):
    assert transcribe(api, ws, duration="9999").json()["seconds"] == 60


def test_monthly_limit_blocks_with_clear_message_before_provider_call(api, ws, monkeypatch):
    Plan.objects.filter(code="free").update(voice_minutes_monthly=1)
    assert transcribe(api, ws, duration="50").status_code == 200
    called = []
    monkeypatch.setattr(MockVoiceProvider, "transcribe", lambda *a, **k: called.append(1))
    r = transcribe(api, ws, duration="20")
    assert r.status_code == 429 and r.json()["code"] == "limit_exceeded"
    assert "voice minutes" in r.json()["detail"] and called == []
    assert speak(api, ws, "x" * 200).status_code == 429
    assert VoiceEvent.objects.count() == 1


def test_limit_follows_plan_upgrade(api, ws):
    from billing import services as billing

    Plan.objects.filter(code="free").update(voice_minutes_monthly=0)
    assert transcribe(api, ws).status_code == 429
    billing.start_trial(ws)  # pro trial: 300 minutes
    assert transcribe(api, ws).status_code == 200
    assert services.limit_seconds(ws) == 300 * 60


def test_validation_errors(api, ws):
    base = f"/api/workspaces/{ws.id}/voice/"
    assert api.post(base + "transcribe/", {"language": "en"}, format="multipart").status_code == 400
    assert transcribe(api, ws, language="fr").status_code == 400
    assert transcribe(api, ws, audio(ctype="text/html")).status_code == 415
    with override_settings(VOICE_MAX_UPLOAD_BYTES=10):
        assert transcribe(api, ws, audio(b"x" * 100)).status_code == 413
    assert transcribe(api, ws, duration="abc").status_code == 400
    assert speak(api, ws, "hi", "fr").status_code == 400
    assert speak(api, ws, "x" * 2000).status_code == 400
    assert VoiceEvent.objects.count() == 0


def test_provider_failure_is_clean_and_not_billed(api, ws, monkeypatch):
    def boom(*a, **k):
        raise RuntimeError("provider down")

    monkeypatch.setattr(MockVoiceProvider, "transcribe", boom)
    r = transcribe(api, ws)
    assert r.status_code == 502 and "provider down" not in r.content.decode()
    ev = VoiceEvent.objects.get()
    assert ev.status == "error" and ev.seconds == 0 and services.used_seconds(ws) == 0


def test_viewer_cannot_use_voice_but_can_see_usage(api, ws, bob):
    Membership.objects.create(workspace=ws, user=bob, role="viewer")
    api.force_authenticate(bob)
    assert transcribe(api, ws).status_code == 403
    assert speak(api, ws).status_code == 403
    assert api.get(f"/api/workspaces/{ws.id}/voice/usage/").status_code == 200


def test_cross_workspace_voice_endpoints_404(api, alice, bob):
    bob_ws = Workspace.objects.for_user(bob).get()
    api.force_authenticate(alice)
    assert transcribe(api, bob_ws).status_code == 404
    assert speak(api, bob_ws).status_code == 404
    assert api.get(f"/api/workspaces/{bob_ws.id}/voice/usage/").status_code == 404
    assert VoiceEvent.objects.count() == 0


# ---------- live provider routing (no silent fallback) ----------
def test_live_voice_refused_unless_enabled(api, ws):
    with override_settings(VOICE_PROVIDER="openai", AI_ALLOW_LIVE_CALLS=False):
        r = transcribe(api, ws)
    assert r.status_code == 403 and "disabled" in r.json()["detail"]
    with override_settings(VOICE_PROVIDER="openai", AI_ALLOW_LIVE_CALLS=True, OPENAI_API_KEY=""):
        assert transcribe(api, ws).status_code == 403


def test_byok_voice_uses_user_key_and_is_not_plan_limited(api, ws, monkeypatch):
    from ai_gateway import crypto

    ProviderCredential.objects.create(
        workspace=ws,
        provider="openai",
        encrypted_key=crypto.encrypt("sk-user-key-1234"),
        last4="1234",
    )
    Plan.objects.filter(code="free").update(voice_minutes_monthly=0)  # platform allowance is zero
    seen = {}

    def fake_transcribe(self, audio, ctype, lang):
        from ai_gateway.voice.base import Transcript

        seen["key"] = self._key
        return Transcript("openai", "hi", lang)

    monkeypatch.setattr(OpenAIVoiceProvider, "transcribe", fake_transcribe)
    with override_settings(
        VOICE_PROVIDER="openai", AI_ALLOW_LIVE_CALLS=True, OPENAI_API_KEY="platform"
    ):
        r = transcribe(api, ws)
    assert r.status_code == 200 and seen["key"] == "sk-user-key-1234"
    ev = VoiceEvent.objects.get()
    assert ev.key_source == "byok" and services.used_seconds(ws) == 0


def test_openai_adapter_requests(monkeypatch):
    calls = []

    class Resp:
        content = b"MP3DATA"

        def raise_for_status(self):
            pass

        def json(self):
            return {"text": "namaste"}

    def fake_post(url, **kw):
        calls.append((url, kw))
        return Resp()

    monkeypatch.setattr("ai_gateway.voice.openai_voice.requests.post", fake_post)
    p = OpenAIVoiceProvider("sk-x")
    assert p.transcribe(b"abc", "audio/webm", "bn").text == "namaste"
    assert calls[0][0].endswith("/transcriptions") and calls[0][1]["data"]["language"] == "bn"
    assert calls[0][1]["headers"]["Authorization"] == "Bearer sk-x"
    sp = p.synthesize("hello", "en")
    assert sp.audio == b"MP3DATA" and sp.content_type == "audio/mpeg"
    assert calls[1][0].endswith("/speech")
