"""OpenAI speech adapter (whisper STT, tts). Live; only used when AI_ALLOW_LIVE_CALLS=true.

Not exercised against the real API in this repo (no key/network): unit-tested with mocked HTTP.
"""

from __future__ import annotations

import requests

from .base import Speech, Transcript

BASE = "https://api.openai.com/v1/audio"


class OpenAIVoiceProvider:
    name = "openai"

    def __init__(self, api_key: str):
        self._key = api_key

    def _headers(self) -> dict:
        return {"Authorization": f"Bearer {self._key}"}

    def transcribe(self, audio: bytes, content_type: str, language: str) -> Transcript:
        resp = requests.post(
            f"{BASE}/transcriptions",
            headers=self._headers(),
            data={"model": "whisper-1", "language": language},
            files={"file": ("audio", audio, content_type)},
            timeout=60,
        )
        resp.raise_for_status()
        return Transcript(self.name, resp.json()["text"], language)

    def synthesize(self, text: str, language: str) -> Speech:
        resp = requests.post(
            f"{BASE}/speech",
            headers=self._headers(),
            json={"model": "tts-1", "voice": "alloy", "input": text, "response_format": "mp3"},
            timeout=60,
        )
        resp.raise_for_status()
        return Speech(self.name, resp.content, "audio/mpeg")
