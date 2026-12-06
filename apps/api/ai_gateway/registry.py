from __future__ import annotations

from dataclasses import dataclass


@dataclass(frozen=True)
class ModelSpec:
    id: str
    provider: str  # mock | openai | anthropic | gemini | ollama
    label: str
    plans: tuple[str, ...]  # plans for which the PLATFORM pays
    litellm_name: str = ""

    @property
    def is_mock(self) -> bool:
        return self.provider == "mock"


ALL = ("free", "starter", "pro")

MODELS: dict[str, ModelSpec] = {
    m.id: m
    for m in [
        ModelSpec("mock-1", "mock", "Mock (deterministic)", ALL),
        ModelSpec("openai-mini", "openai", "OpenAI small", ALL, "gpt-4o-mini"),
        ModelSpec("openai-large", "openai", "OpenAI large", ("pro",), "gpt-4o"),
        ModelSpec(
            "claude-fast", "anthropic", "Claude fast", ("starter", "pro"), "claude-haiku-4-5"
        ),
        ModelSpec("claude-large", "anthropic", "Claude large", ("pro",), "claude-sonnet-4-5"),
    ]
}


def get_model(model_id: str) -> ModelSpec | None:
    return MODELS.get(model_id)
