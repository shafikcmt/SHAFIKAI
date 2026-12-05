from __future__ import annotations

from abc import ABC, abstractmethod
from dataclasses import dataclass


@dataclass(frozen=True)
class CompletionRequest:
    prompt: str
    model: str = "mock-1"


@dataclass(frozen=True)
class CompletionResult:
    text: str
    provider: str
    model: str
    input_tokens: int
    output_tokens: int


class Provider(ABC):
    """Interface every AI provider adapter implements. Callers use it via the gateway only."""

    name: str

    @abstractmethod
    def complete(self, request: CompletionRequest) -> CompletionResult: ...
