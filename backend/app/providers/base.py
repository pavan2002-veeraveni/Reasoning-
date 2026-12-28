from dataclasses import dataclass, field
from typing import Any, Protocol


@dataclass(frozen=True)
class CallOptions:
    model: str = "gpt-4o-mini"
    temperature: float = 0.0
    max_output_tokens: int = 512
    timeout_seconds: float = 15.0
    json_mode: bool = True
    sample_index: int = 0
    task_hint: str = "generic"


@dataclass
class ProviderResponse:
    content: str
    model: str
    prompt_tokens: int = 0
    completion_tokens: int = 0
    total_tokens: int = 0
    raw_meta: dict[str, Any] = field(default_factory=dict)


class ModelProvider(Protocol):
    name: str

    def generate(self, messages: list[dict[str, str]], options: CallOptions) -> ProviderResponse:
        ...
