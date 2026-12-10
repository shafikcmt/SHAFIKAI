"""Provider interface. Every AI call in the app goes through an implementation of this."""

from abc import ABC, abstractmethod
from collections.abc import Iterator
from dataclasses import dataclass, field
from typing import Literal

Role = Literal["system", "user", "assistant"]


@dataclass(frozen=True)
class Message:
    role: Role
    content: str


@dataclass(frozen=True)
class CompletionRequest:
    model: str
    messages: tuple[Message, ...]
    max_tokens: int = 512
    api_key: str | None = field(default=None, repr=False)  # BYOK key; never logged


@dataclass(frozen=True)
class CompletionResult:
    provider: str
    model: str
    content: str
    input_tokens: int
    output_tokens: int
    metadata: dict[str, str] = field(default_factory=dict)

    @property
    def total_tokens(self) -> int:
        return self.input_tokens + self.output_tokens


@dataclass(frozen=True)
class StreamChunk:
    """A piece of streamed text. The final chunk carries `result` with token counts."""

    delta: str = ""
    result: CompletionResult | None = None


class ProviderError(Exception):
    """A provider call failed. The message is safe to show to the user."""


class Provider(ABC):
    name: str

    @abstractmethod
    def complete(self, request: CompletionRequest) -> CompletionResult:
        """Return a completion. Implementations must report token counts."""

    def stream(self, request: CompletionRequest) -> Iterator[StreamChunk]:
        """Default streaming: one chunk with the whole completion."""
        result = self.complete(request)
        yield StreamChunk(delta=result.content)
        yield StreamChunk(result=result)
