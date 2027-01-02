"""Answer a question about one moment of a scenario.

Order of work: rebuild the snapshot, decide what the question needs, search the handbook, check
the evidence if that is switched on, build the prompt, ask the model, check the answer. Each
request is independent. Requests for flight guidance are stopped before this (scope.py).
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
from backend.app.rag.bm25 import SearchResult
from backend.app.rag.search import Found, HandbookSearch
from backend.app.services.evidence import Assessment, EvidenceCheck, Support, assess
from backend.app.services.procedures import without_procedures
from backend.app.services.routing import Route, handbook_parts, route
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
    routing: bool = True  # False: the handbook is searched for every question
    evidence: EvidenceCheck = EvidenceCheck.OFF
    procedures: bool = False  # True: questions on how to fly manoeuvres are answered too


# The configurations of the evaluation protocol. E7 supplies the same inputs as E3;
# its fine-tuned adapter is loaded by the inference server. They had no routing, no check of the
# evidence and no restriction of procedures.
_EARLIER = {"routing": False, "procedures": True}
CONFIGURATIONS = {
    "E0": Configuration(retrieval=False, telemetry=TelemetryContext.NONE, **_EARLIER),
    "E2": Configuration(retrieval=False, telemetry=TelemetryContext.HISTORY, **_EARLIER),
    "E3": Configuration(retrieval=True, telemetry=TelemetryContext.HISTORY, **_EARLIER),
    "E7": Configuration(retrieval=True, telemetry=TelemetryContext.HISTORY, **_EARLIER),
    "T1": Configuration(retrieval=True, telemetry=TelemetryContext.CURRENT, **_EARLIER),
}


ABSTENTION = (
    "The available Chapter 8 (Flight Instruments) references do not establish an answer to this "
    "question, so AeroTutor does not answer it. You can ask about the readings of this replay, or "
    "about how the flight instruments work."
)


@dataclass(frozen=True)
class Source:
    label: str
    result: SearchResult
    cited: bool


@dataclass(frozen=True)
class CopilotAnswer:
    snapshot: Snapshot
    generation: GenerationResult
    messages: tuple[Message, ...]  # exactly what the model received; empty if it was not asked
    sources: tuple[Source, ...]
    omitted_passages: int  # found, but left out because the prompt was full
    notices: tuple[Notice, ...]
    reading_notes: tuple[str, ...]  # shown to the trainee, never sent to the model
    retrieval_time: float
    route: Route | None  # None: routing is off
    search_method: str  # "hybrid", "bm25" or "none"
    search_problem: str | None  # why the preferred search was not used
    assessment: Assessment | None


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
    results: Sequence[SearchResult], missing: Sequence[str] = (),
) -> list[Message]:
    readings = None
    if configuration.telemetry is not TelemetryContext.NONE:
        past = {o.index: o for o in scenario.observations[:snapshot.position + 1]}
        readings = describe_snapshot(
            snapshot, past, history=configuration.telemetry is TelemetryContext.HISTORY)
    return build_copilot_messages(question, readings, [passage_text(r) for r in results],
                                  missing)


def removal_notices(removed: Sequence[str]) -> list[Notice]:
    if not removed:
        return []
    return [Notice("procedure_omitted", f"Not answered: \"{' '.join(removed)}\" AeroTutor does not "
                   "explain how to fly manoeuvres or emergency procedures, so the model did not "
                   "receive this part of the question.")]


def evidence_notices(assessment: Assessment | None, missing: Sequence[str]) -> list[Notice]:
    notices = []
    if missing:
        notices.append(Notice("evidence_partial", "The handbook passages that were found do not "
                              f"answer this part: \"{'; '.join(missing)}\" Do not rely on what the "
                              "answer says about it."))
    if assessment and assessment.support is Support.CONFLICTING:
        notices.append(Notice("evidence_conflicting",
                              "The handbook passages may disagree with each other."))
    return notices


@dataclass(frozen=True)
class Prepared:
    """What was decided about a question before a model writes the answer."""

    route: Route | None  # None: routing is off
    search: Found
    assessment: Assessment | None
    passages: list[SearchResult]  # the ones to supply
    missing: tuple[str, ...]  # parts of the question that the handbook does not answer
    abstain: bool


def prepare(
    question: str, configuration: Configuration, retriever: HandbookSearch | None,
    passage_limit: int, client: LLMClient,
) -> Prepared:
    """Route the question, search the handbook and check the evidence."""
    chosen = route(question) if configuration.routing else None
    if not configuration.retrieval or retriever is None or chosen is Route.TELEMETRY:
        return Prepared(chosen, Found([], "none"), None, [], (), False)
    search = retriever.search(question, passage_limit)
    if chosen is Route.HANDBOOK and not search.results:
        chosen = Route.OUTSIDE
    parts = handbook_parts(question)
    assessment = assess(configuration.evidence, question, parts, search.results,
                        retriever.lexical, client)
    if assessment is None:
        return Prepared(chosen, search, None, search.results, (), False)
    if assessment.answerable:
        kept = [r for r in search.results if r.passage.id in assessment.supporting]
        return Prepared(chosen, search, assessment, kept, assessment.unsupported, False)
    # A question that also asks about readings still gets that part of its answer.
    return Prepared(chosen, search, assessment, [], tuple(parts), chosen is not Route.COMBINED)


def ask(
    question: str, scenario: Scenario, position: int, configuration: Configuration,
    retriever: HandbookSearch | None, passage_limit: int,
    client: LLMClient, settings: GenerationSettings,
) -> CopilotAnswer:
    removed: list[str] = []
    if not configuration.procedures:
        question, removed = without_procedures(question)  # the model never sees these parts
    snapshot = take_snapshot(scenario, position)
    started = time.perf_counter()
    prepared = prepare(question, configuration, retriever, passage_limit, client)
    chosen, search, assessment = prepared.route, prepared.search, prepared.assessment
    found, missing = prepared.passages, prepared.missing
    retrieval_time = time.perf_counter() - started - (assessment.time_s if assessment else 0.0)
    if prepared.abstain:
        logger.info("question not answered: route=%s search=%s evidence=%s by %s (%.2fs)",
                    chosen and chosen.value, search.method, assessment.support.value,
                    assessment.method, assessment.time_s)
        return CopilotAnswer(
            snapshot=snapshot,
            generation=GenerationResult(ABSTENTION, "", "abstained", 0, 0, None, 0.0),
            messages=(), sources=(), omitted_passages=0,
            notices=(*removal_notices(removed), Notice("evidence_missing", "This reply is a fixed text. No model wrote it, "
                            "because the handbook passages that were found do not seem to contain "
                            "the answer."),),
            reading_notes=(), retrieval_time=retrieval_time, route=chosen,
            search_method=search.method, search_problem=search.fallback, assessment=assessment)

    used = list(found)
    while True:
        messages = build_prompt(question, scenario, snapshot, configuration, used, missing)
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
    notices = [*removal_notices(removed), *evidence_notices(assessment, missing),
               *check_answer(generation.text, messages[-1].content, len(used))]
    if generation.finish_reason == "length":
        notices.append(Notice("answer_cut", "The answer reached the length limit and is cut off."))
    # Sizes and times only: the trainee's text is not logged.
    logger.info(
        "answer finished: scenario=%s position=%d retrieval=%s route=%s search=%s evidence=%s "
        "evidence_time=%.2fs telemetry=%s passages=%d "
        "omitted=%d prompt_tokens=%d output_tokens=%d total=%.2fs notices=%s",
        scenario.id, position, configuration.retrieval, chosen and chosen.value, search.method,
        assessment and f"{assessment.support.value} by {assessment.method}",
        assessment.time_s if assessment else 0.0, configuration.telemetry.value, len(used),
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
        retrieval_time=retrieval_time, route=chosen, search_method=search.method,
        search_problem=search.fallback, assessment=assessment,
    )
