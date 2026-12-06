"""Deterministic voice provider for tests/dev. No network, no real models."""

from __future__ import annotations

import hashlib
import io
import math
import struct
import wave

from django.conf import settings

from .base import Speech, Transcript

# Test convention: audio that starts with this prefix "contains" the UTF-8 text after it, so Bangla
# and English round-trips can be asserted. Any other audio gets a stable placeholder transcript.
MOCK_AUDIO_PREFIX = b"MOCKAUDIO:"
RATE = 8000


class MockVoiceProvider:
    name = "mock"

    def transcribe(self, audio: bytes, content_type: str, language: str) -> Transcript:
        if audio.startswith(MOCK_AUDIO_PREFIX):
            text = audio[len(MOCK_AUDIO_PREFIX) :].decode("utf-8", errors="replace")
        else:
            digest = hashlib.sha256(audio).hexdigest()[:8]
            text = f"[mock transcript:{language}:{digest}]"
        return Transcript(self.name, text, language)

    def synthesize(self, text: str, language: str) -> Speech:
        # A short deterministic tone, as a valid WAV, so a browser <audio> element can play it.
        seconds = max(1, math.ceil(len(text) / settings.VOICE_TTS_CHARS_PER_SECOND))
        freq = 440 if language == "en" else 330
        buf = io.BytesIO()
        with wave.open(buf, "wb") as w:
            w.setnchannels(1)
            w.setsampwidth(2)
            w.setframerate(RATE)
            frames = bytearray()
            for i in range(RATE * min(seconds, 5)):
                v = int(2000 * math.sin(2 * math.pi * freq * i / RATE)) if i < RATE // 4 else 0
                frames += struct.pack("<h", v)
            w.writeframes(bytes(frames))
        return Speech(self.name, buf.getvalue(), "audio/wav")
