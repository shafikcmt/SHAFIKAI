from __future__ import annotations

from dataclasses import dataclass
from typing import Protocol


@dataclass(frozen=True)
class Transcript:
    provider: str
    text: str
    language: str


@dataclass(frozen=True)
class Speech:
    provider: str
    audio: bytes
    content_type: str


class STTProvider(Protocol):
    name: str

    def transcribe(self, audio: bytes, content_type: str, language: str) -> Transcript: ...


class TTSProvider(Protocol):
    name: str

    def synthesize(self, text: str, language: str) -> Speech: ...
