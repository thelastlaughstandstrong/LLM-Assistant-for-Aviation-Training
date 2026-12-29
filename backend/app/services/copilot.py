"""Answer a question about one moment of a scenario.

Order of work: rebuild the snapshot, describe it, search the handbook, build the
prompt, ask the model, check the answer. Each request is independent.
"""

from __future__ import annotations

import logging
import time
from collections.abc import Sequence
from dataclasses import dataclass
from enum import Enum

from backend.app.context.telemetry import describe_snapshot
from backend.app.llm.client import (
    GenerationResult, GenerationSettings, LLMClient, LLMResponseError, Message, PromptTooLongError,
)
from backend.app.prompts.copilot import build_copilot_messages
from backend.app.rag.bm25 import BM25Retriever, SearchResult
from backend.app.services.validation import Notice, check_answer, cited_labels
from backend.app.simulation.events import opposite_vertical_speed
from backend.app.simulation.scenario import VARIABLES, Scenario
from backend.app.simulation.state import Snapshot, take_snapshot

logger = logging.getLogger(__name__)


class TelemetryContext(str, Enum):
    NONE = "none"
    CURRENT = "current"  # current readings only
    HISTORY = "history"  # current readings, earlier readings and calculated changes


@dataclass(frozen=True)
class Configuration:
    """What the model may see. Set by the server or an experiment, never by a client."""

    retrieval: bool = True
    telemetry: TelemetryContext = TelemetryContext.HISTORY


# The configurations of the evaluation protocol. E7 supplies the same inputs as E3;
# its fine-tuned adapter is loaded by the inference server.
CONFIGURATIONS = {
    "E0": Configuration(retrieval=False, telemetry=TelemetryContext.NONE),
    "E2": Configuration(retrieval=False, telemetry=TelemetryContext.HISTORY),
    "E3": Configuration(retrieval=True, telemetry=TelemetryContext.HISTORY),
    "E7": Configuration(retrieval=True, telemetry=TelemetryContext.HISTORY),
    "T1": Configuration(retrieval=True, telemetry=TelemetryContext.CURRENT),
}


@dataclass(frozen=True)
class Source:
    label: str
    result: SearchResult
    cited: bool


@dataclass(frozen=True)
class CopilotAnswer:
    snapshot: Snapshot
    generation: GenerationResult
    messages: tuple[Message, ...]  # exactly what the model received
    sources: tuple[Source, ...]
    omitted_passages: int  # found, but left out because the prompt was full
    notices: tuple[Notice, ...]
    reading_notes: tuple[str, ...]  # shown to the trainee, never sent to the model
    retrieval_time: float


def reading_notes(scenario: Scenario, position: int) -> list[str]:
    """Facts about the readings that a trainee should know when judging the answer.

    They come from code, so they appear even if the model overlooks the problem.
    """
    past = scenario.observations[:position + 1]
    now = past[-1]
    notes = []
    for variable in VARIABLES:
        old = now.last_updated.get(variable.key)
        if now.values[variable.key] is None:
            notes.append(f"{variable.label} was not available at this moment.")
        elif old is not None:
            notes.append(f"{variable.label} was last updated at observation {old}, "
                         f"{position - old} observations earlier.")
    if opposite_vertical_speed(past):
        notes.append("Altitude was changing in the opposite direction to the vertical speed "
                     "reading. The readings do not show which one is wrong.")
    return notes


def passage_text(result: SearchResult) -> str:
    passage = result.passage
    return f"({passage.section}, {passage.pages})\n{passage.text}"


def build_prompt(
    question: str, scenario: Scenario, snapshot: Snapshot, configuration: Configuration,
    results: Sequence[SearchResult],
) -> list[Message]:
    readings = None
    if configuration.telemetry is not TelemetryContext.NONE:
        past = {o.index: o for o in scenario.observations[:snapshot.position + 1]}
        readings = describe_snapshot(
            snapshot, past, history=configuration.telemetry is TelemetryContext.HISTORY)
    return build_copilot_messages(question, readings, [passage_text(r) for r in results])


def ask(
    question: str, scenario: Scenario, position: int, configuration: Configuration,
    retriever: BM25Retriever | None, passage_limit: int,
    client: LLMClient, settings: GenerationSettings,
) -> CopilotAnswer:
    snapshot = take_snapshot(scenario, position)
    started = time.perf_counter()
    found: list[SearchResult] = []
    if configuration.retrieval and retriever is not None:
        found = retriever.search(question, passage_limit)
    retrieval_time = time.perf_counter() - started

    used = list(found)
    while True:
        messages = build_prompt(question, scenario, snapshot, configuration, used)
        try:
            generation = client.generate(messages, settings)
            break
        except PromptTooLongError:
            # Leave out the least relevant passage as a whole. Text is never cut, and
            # readings are never dropped, because both could change the meaning.
            if not used:
                raise
            used.pop()
    if not generation.text:
        raise LLMResponseError("The model returned an empty answer.")

    cited = cited_labels(generation.text)
    notices = check_answer(generation.text, messages[-1].content, len(used))
    if generation.finish_reason == "length":
        notices.append(Notice("answer_cut", "The answer reached the length limit and is cut off."))
    # Sizes and times only: the trainee's text is not logged.
    logger.info(
        "answer finished: scenario=%s position=%d retrieval=%s telemetry=%s passages=%d "
        "omitted=%d prompt_tokens=%d output_tokens=%d total=%.2fs notices=%s",
        scenario.id, position, configuration.retrieval, configuration.telemetry.value, len(used),
        len(found) - len(used), generation.prompt_tokens, generation.output_tokens,
        generation.total_time, [notice.code for notice in notices],
    )
    return CopilotAnswer(
        snapshot=snapshot,
        generation=generation,
        messages=tuple(messages),
        sources=tuple(Source(f"P{n}", result, f"P{n}" in cited)
                      for n, result in enumerate(used, start=1)),
        omitted_passages=len(found) - len(used),
        notices=tuple(notices),
        reading_notes=tuple(reading_notes(scenario, position)),
        retrieval_time=retrieval_time,
    )
