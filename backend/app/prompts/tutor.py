"""Build the messages sent to the language model.

The API and the development benchmark both use this module, so the benchmark
measures the prompt that the application really sends.
"""

from __future__ import annotations

from collections.abc import Sequence

from backend.app.llm.client import Message

PROMPT_VERSION = 2

_ROLE_AND_RULES = (
    "You are AeroTutor, an educational assistant for simulated flight training. "
    "Answer the trainee's question using the simulator readings and reference passages "
    "supplied with it. If the supplied information is not enough to answer, say so and "
    "name what is missing. Do not state anything as fact that the supplied information "
    "does not support."
)
_LENGTH = "Answer in at most 120 words of plain text."


def passage_labels(count: int) -> list[str]:
    return [f"P{number}" for number in range(1, count + 1)]


def system_prompt(passage_count: int) -> str:
    """Citation instructions name only the labels that exist.

    Version 1 always gave "[P1]" as an example, and models copied it into
    answers to questions that had no passages.
    """
    if passage_count:
        labels = ", ".join(f"[{label}]" for label in passage_labels(passage_count))
        citation = (
            "When you use a passage, cite its label in square brackets. "
            f"The only labels you may cite are: {labels}."
        )
    else:
        citation = "No reference passages are supplied, so do not cite any source or add labels."
    return f"{_ROLE_AND_RULES} {citation} {_LENGTH}"


def user_message(question: str, observations: str | None, passages: Sequence[str]) -> str:
    parts = [observations] if observations else []
    if passages:
        heading = "Reference passage" if len(passages) == 1 else "Reference passages"
        labelled = [f"[{label}] {text}"
                    for label, text in zip(passage_labels(len(passages)), passages)]
        parts.append(f"{heading}\n" + "\n\n".join(labelled))
    return "\n\n".join([*parts, f"Question: {question}"])


def build_messages(
    question: str, observations: str | None = None, passages: Sequence[str] = ()
) -> list[Message]:
    return [
        Message("system", system_prompt(len(passages))),
        Message("user", user_message(question, observations, passages)),
    ]
