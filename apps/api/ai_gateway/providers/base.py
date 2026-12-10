"""Provider interface. Every AI call in the app goes through an implementation of this."""

from abc import ABC, abstractmethod
from collections.abc import Iterator
from dataclasses import dataclass, field
from typing import Literal

Role = Literal["system", "user", "assistant", "tool"]


@dataclass(frozen=True)
class ToolCall:
    """A tool the model asked to run. `arguments` is already parsed JSON."""

    id: str
    name: str
    arguments: dict


@dataclass(frozen=True)
class ToolSpec:
    """A tool offered to the model (JSON-schema parameters, OpenAI style)."""

    name: str
    description: str
    parameters: dict


@dataclass(frozen=True)
class Message:
    role: Role
    content: str
    tool_calls: tuple[ToolCall, ...] = ()  # assistant turns that called tools
    tool_call_id: str | None = None  # tool results answer this call


@dataclass(frozen=True)
class CompletionRequest:
    model: str
    messages: tuple[Message, ...]
    max_tokens: int = 512
    tools: tuple[ToolSpec, ...] = ()
    api_key: str | None = field(default=None, repr=False)  # BYOK key; never logged


@dataclass(frozen=True)
class CompletionResult:
    provider: str
    model: str
    content: str
    input_tokens: int
    output_tokens: int
    tool_calls: tuple[ToolCall, ...] = ()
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
