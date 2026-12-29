"""The models that a trainee can choose, and the client that asks the chosen one.

Both choices share one loaded base model. Each request states how strongly the adapter
applies, so overlapping questions cannot change each other's model. The choices are fixed
here: API clients send an id, never a path or an inference setting.
"""

from __future__ import annotations

from dataclasses import dataclass

from backend.app.llm.adapters import adapter_alias
from backend.app.llm.client import LLMClient, LLMTimeoutError, ModelNotAvailableError

BASE_MODEL = "qwen3-4b-q4"
DEFAULT = "E3"


@dataclass(frozen=True)
class Choice:
    label: str
    adapter: str | None  # folder in adapters/


CHOICES = {
    "E3": Choice("E3, base model", None),
    "E8": Choice("E8, aviation fine-tuned", "e8-main-20261228-1236"),
}


@dataclass(frozen=True)
class Selected:
    client: LLMClient
    model: str  # technical name, as in the evaluation records
    label: str


def can_choose(configured_model: str) -> bool:
    """False if the backend was set to one fixed model, for example to E7 for an experiment."""
    return configured_model == BASE_MODEL


def select(client: LLMClient, configured_model: str, choice_id: str | None) -> Selected:
    """The client for one request. Without a choice, the default or the fixed model answers."""
    if not can_choose(configured_model):
        if choice_id is not None:
            raise ModelNotAvailableError(f"The backend is set to {configured_model!r} only.")
        return Selected(client, configured_model, configured_model)
    choice = CHOICES[choice_id or DEFAULT]
    name = adapter_alias(BASE_MODEL, choice.adapter) if choice.adapter else BASE_MODEL
    return Selected(client.for_adapter(choice.adapter), name, choice.label)


def is_available(client: LLMClient, choice: Choice) -> bool:
    """Whether a running server can answer as this model. For display: generating checks again."""
    if choice.adapter is None:
        return True
    try:
        return choice.adapter in client.loaded_adapters()
    except LLMTimeoutError:  # busy with an answer, so nothing is known to be wrong
        return True
