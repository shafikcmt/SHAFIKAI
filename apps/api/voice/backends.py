"""Speech-to-text backends. Pick one with VOICE_STT_BACKEND.

- `mock`: offline, for tests and local development.
- `groq`: Groq's hosted Whisper (free tier, needs GROQ_API_KEY). Groq states it does not
  train on API data.
- `openai`: OpenAI Whisper (paid, needs OPENAI_API_KEY).
Text-to-speech runs in the browser (Web Speech API), so it costs nothing and no text leaves
the device for it.
"""

from dataclasses import dataclass

import httpx
from django.conf import settings

TIMEOUT = httpx.Timeout(60.0, connect=5.0)
ENDPOINTS = {
    "groq": ("https://api.groq.com/openai/v1/audio/transcriptions", "GROQ_API_KEY"),
    "openai": ("https://api.openai.com/v1/audio/transcriptions", "OPENAI_API_KEY"),
}


class VoiceError(Exception):
    """Shown to the user."""


@dataclass(frozen=True)
class Transcript:
    text: str
    seconds: float | None  # length the backend measured, when it reports one


def http_client() -> httpx.Client:
    return httpx.Client(timeout=TIMEOUT)


def name() -> str:
    return settings.VOICE_STT_BACKEND


def available() -> bool:
    backend = name()
    if backend == "mock":
        return True
    if backend not in ENDPOINTS:
        return False
    return bool(getattr(settings, ENDPOINTS[backend][1], None))


def transcribe(audio: bytes, *, filename: str, mime: str, language: str = "") -> Transcript:
    backend = name()
    if backend == "mock":
        # Deterministic: tests can check the language hint went through.
        return Transcript(
            text=f"[mock transcript {language or 'auto'}, {len(audio)} bytes]", seconds=None
        )
    if not available():
        raise VoiceError("Voice input is not set up on this server yet.")
    url, key_setting = ENDPOINTS[backend]
    data = {
        "model": settings.VOICE_STT_MODEL,
        "response_format": "verbose_json",
        "temperature": "0",
    }
    if language:
        data["language"] = language
    try:
        with http_client() as client:
            res = client.post(
                url,
                data=data,
                files={"file": (filename, audio, mime)},
                headers={"Authorization": f"Bearer {getattr(settings, key_setting)}"},
            )
        body = res.json()
    except (httpx.HTTPError, ValueError) as exc:
        raise VoiceError("The speech service did not answer. Please try again.") from exc
    if res.status_code == 429:
        raise VoiceError("The speech service is busy. Please try again in a minute.")
    if res.status_code != 200:
        raise VoiceError("The speech service could not read this recording.")
    duration = body.get("duration")
    return Transcript(
        text=str(body.get("text", "")).strip(),
        seconds=float(duration) if isinstance(duration, int | float) else None,
    )
