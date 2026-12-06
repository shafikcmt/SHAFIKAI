from __future__ import annotations

from collections.abc import Iterator
from dataclasses import dataclass
from typing import Protocol


@dataclass(frozen=True)
class CompletionRequest:
    model: str
    prompt: str
    max_tokens: int = 256


@dataclass(frozen=True)
class CompletionResult:
    provider: str
    model: str
    text: str
    input_tokens: int
    output_tokens: int


@dataclass(frozen=True)
class StreamChunk:
    """Either a text delta, or (final=True) the usage totals."""

    text: str = ""
    final: bool = False
    input_tokens: int = 0
    output_tokens: int = 0


class Provider(Protocol):
    name: str

    def complete(self, request: CompletionRequest) -> CompletionResult: ...

    def stream(self, request: CompletionRequest) -> Iterator[StreamChunk]: ...
