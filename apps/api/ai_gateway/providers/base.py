"""Provider interface. Every AI call in the app goes through an implementation of this."""

from abc import ABC, abstractmethod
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


class Provider(ABC):
    name: str

    @abstractmethod
    def complete(self, request: CompletionRequest) -> CompletionResult:
        """Return a completion. Implementations must report token counts."""
