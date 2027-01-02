"""Prompt for questions asked during a replay.

Separate from tutor.py, because the published development benchmark depends on
that prompt. The telemetry and passage format defined here is the one that future
fine-tuning examples must use too.
"""

from __future__ import annotations

from collections.abc import Sequence

from backend.app.llm.client import Message
from backend.app.prompts.tutor import passage_labels, user_message

# Version 1 asked for "what the readings show" and "what a passage says" even when
# none were supplied, and the model then invented them.
COPILOT_PROMPT_VERSION = 2

_ROLE = (
    "You are AeroTutor, an educational assistant for simulated flight training. "
    "Your answers are for training only, never for real flight. "
    "Answer the trainee's question directly, then explain briefly. "
)
_EVIDENCE = (
    "Make clear what comes from the supplied information and what is your own "
    "interpretation. Do not repeat the list of readings. "
    "Quote readings and calculated changes exactly as supplied. "
    "If something needed for the answer is missing, not up to date or contradicted by "
    "another reading, say so and do not guess which reading is right or why. "
    "Do not name a cause unless the supplied information establishes it. "
    "Do not tell the trainee how to fly a real aircraft."
)
_LENGTH = "Answer in at most 120 words of plain text."


def system_prompt(has_readings: bool, passage_count: int, missing: Sequence[str] = ()) -> str:
    """The same for every configuration, except for what it says is supplied. `missing` is only
    used after a check of the evidence, which is off in every earlier evaluation."""
    readings = (
        "Readings from the replay are supplied." if has_readings else
        "No readings are supplied. If the question needs them, say so and do not invent any."
    )
    if passage_count:
        labels = ", ".join(f"[{label}]" for label in passage_labels(passage_count))
        citation = (
            "When you use a passage, cite its label in square brackets. Passages may be "
            f"irrelevant; ignore those. The only labels you may cite are: {labels}."
        )
    else:
        citation = "No reference passages are supplied, so do not cite any source or add labels."
    if missing:
        quoted = "; ".join(f'"{text}"' for text in missing)
        citation += (f" The handbook chapter does not answer this part of the question: {quoted}. "
                     "Say so, and do not answer that part from your own knowledge.")
    return f"{_ROLE}{_EVIDENCE} {readings} {citation} {_LENGTH}"


def build_copilot_messages(
    question: str, readings: str | None, passages: Sequence[str], missing: Sequence[str] = ()
) -> list[Message]:
    return [
        Message("system", system_prompt(readings is not None, len(passages), missing)),
        Message("user", user_message(question, readings, passages)),
    ]
