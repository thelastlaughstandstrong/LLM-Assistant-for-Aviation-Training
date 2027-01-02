"""Check whether the passages that were found establish an answer, before a model writes one.

Two checks: rules (`assess_by_rules`), and the base model with a fixed answer format
(`assess_by_model`). Both can be wrong. Passing a check does not prove that the later answer is
correct, and none of the numbers used here is a probability.
"""

from __future__ import annotations

import difflib
import json
import re
import time
from collections.abc import Sequence
from dataclasses import dataclass, replace
from enum import Enum

from backend.app.llm.client import (
    GenerationSettings, LLMClient, LLMError, LLMTimeoutError, LLMUnavailableError, Message,
)
from backend.app.prompts.tutor import passage_labels
from backend.app.rag.bm25 import SearchResult
from backend.app.rag.hybrid import Lexical


class EvidenceCheck(str, Enum):
    OFF = "off"
    RULES = "rules"
    MODEL = "model"  # falls back to the rules, and says so


class Support(str, Enum):
    SUPPORTED = "supported"  # the passages state the answer
    PARTIAL = "partial"  # they answer only a part
    CONFLICTING = "conflicting"  # they disagree about it
    RELATED = "related_only"  # the same topic, without the answer
    MISSING = "missing"  # nothing about it


ANSWERABLE = (Support.SUPPORTED, Support.PARTIAL, Support.CONFLICTING)


@dataclass(frozen=True)
class Assessment:
    support: Support
    supporting: tuple[str, ...]  # passage ids
    unsupported: tuple[str, ...]  # what was asked for, but is not in the passages
    method: str  # "search", "rules" or "model"
    time_s: float = 0.0
    problem: str | None = None  # why the model's assessment was not used

    @property
    def answerable(self) -> bool:
        return self.support in ANSWERABLE


NOTHING_FOUND = Assessment(Support.MISSING, (), (), "search")

# A. Rules. Chosen on development questions: see docs/EVIDENCE.md.
MIN_COVERED = 0.35
MIN_COSINE = 0.68
# Questions for a kind of fact that similar passages rarely contain, and what would show it.
_DEMANDS = [(re.compile(question, re.IGNORECASE), re.compile(shown, re.IGNORECASE))
            for question, shown in (
    (r"\b(?:price|costs?|how expensive|fine for)\b", r"\$\s?\d|\bdollars\b"),
    (r"\bwho (?:\w+ )?(?:invented|discovered|made|developed|built)\b|\b(?:was|were) \w+ "
     r"(?:invented|discovered)\b|\b(?:which|what) (?:company|manufacturer)\b",
     r"\b(?:invented|discovered) (?:by|in)\b"),
    (r"\b(?:how often|interval|by law|legal(?:ly)?|regulations?)\b",
     r"\bCFR\b|\bregulations?\b|\bevery \d+\b|\b\d+ (?:calendar )?months\b"),
    (r"\b(?:repair(?:ing)?|replace|fix)\b", r"\b(?:repair|replace)\w*\b"),
)]


def _unanswered_demand(question: str, text: str) -> bool:
    return any(asked.search(question) and not shown.search(text) for asked, shown in _DEMANDS)


def assess_by_rules(
    parts: Sequence[str], results: Sequence[SearchResult], lexical: Lexical,
    min_covered: float | None = None, min_cosine: float | None = None,
) -> Assessment:
    """Each part of the question needs passages that contain most of its weighty words."""
    started = time.perf_counter()
    min_covered = MIN_COVERED if min_covered is None else min_covered
    min_cosine = MIN_COSINE if min_cosine is None else min_cosine
    ids = [result.passage.id for result in results]
    text = "\n".join(result.passage.text for result in results)
    similar = max((r.cosine for r in results if r.cosine is not None), default=1.0) >= min_cosine
    unsupported = [part for part in parts if not similar or _unanswered_demand(part, text)
                   or lexical.coverage(part, ids) < min_covered]
    support = (Support.SUPPORTED if not unsupported else
               Support.PARTIAL if len(unsupported) < len(parts) else Support.RELATED)
    # Rules cannot tell which passage holds the answer, so all of them are kept.
    return Assessment(support, tuple(ids) if support in ANSWERABLE else (), tuple(unsupported),
                      "rules", time.perf_counter() - started)


# B. The base model. The server only allows JSON of this form, in this order: what is asked and
# quoted comes before the verdict, so that the verdict can follow from it.
MAX_TOKENS = 300
TIMEOUT = 20.0
_SYSTEM = (
    "You check whether reference passages contain the answer to a question. You do not answer the "
    "question, and you do not use your own knowledge. Passages are often about the same topic "
    "without giving the answer: that is not enough.\n"
    "Split the question into the separate things that it asks for. For each one, copy the short "
    "piece of a passage that states the answer, word for word and at most 20 words, and give that "
    "passage's label. If "
    "no passage states the answer, leave the quote empty and use the label \"none\".\n"
    "Then choose the classification:\n"
    "supported: every thing asked for is stated in the passages.\n"
    "partial: at least one thing is stated and at least one is not.\n"
    "conflicting: passages contradict each other about the answer.\n"
    "related_only: the passages are about the topic, but do not state the answer.\n"
    "missing: the passages are about something else."
)


# Without this, the model sometimes ended an English quote in Chinese. Quotation marks and
# backslashes are left out because the pattern applies inside JSON.
_LATIN = r"^[ !#-\[\]-~\u00a0-\u024f\u2010-\u2030]{0,%d}$"
MIN_QUOTED = 0.8  # share of a quote's words that must follow each other in the passage


def assessment_schema(labels: Sequence[str]) -> dict:
    asked = {"type": "object", "additionalProperties": False,
             "required": ["asks_for", "quote", "passage"],
             "properties": {"asks_for": {"type": "string", "pattern": _LATIN % 100},
                            "quote": {"type": "string", "pattern": _LATIN % 160},
                            "passage": {"enum": [*labels, "none"]}}}
    return {"type": "object", "additionalProperties": False, "required": ["parts", "classification"],
            "properties": {"parts": {"type": "array", "minItems": 1, "maxItems": 3, "items": asked},
                           "classification": {"enum": [support.value for support in Support]}}}


def assessment_messages(
    question: str, parts: Sequence[str], results: Sequence[SearchResult],
) -> list[Message]:
    passages = "\n\n".join(
        f"[{label}] {result.passage.section}\n{result.passage.text}"
        for label, result in zip(passage_labels(len(results)), results))
    only = ""
    if list(parts) != [question]:
        only = "\nCheck only this, and ignore the rest of the question: " + " / ".join(parts)
    return [Message("system", _SYSTEM),
            Message("user", f"Passages:\n\n{passages}\n\nQuestion: {question}{only}")]


def _words(text: str) -> list[str]:
    return re.findall(r"[a-z0-9]+", text.lower())


def is_quoted(quote: str, text: str) -> bool:
    """Whether the quote is in the text, apart from a wrong word or a cut end."""
    wanted, given = _words(quote), _words(text)
    if len(wanted) < 2:
        return False
    blocks = difflib.SequenceMatcher(None, wanted, given, autojunk=False).get_matching_blocks()
    # Single words match anywhere by chance, so only runs of three or more count.
    return sum(b.size for b in blocks
               if b.size >= min(3, len(wanted))) >= MIN_QUOTED * len(wanted)


def read_assessment(text: str, results: Sequence[SearchResult]) -> Assessment:
    """Check the model's JSON. Raises ValueError if it cannot be used.

    The model's words are not trusted: a label must belong to a supplied passage, and a quote that
    is not in that passage does not count as support."""
    try:
        data = json.loads(text)
        parts = [(str(p["asks_for"]).strip(), str(p["quote"]), p["passage"])
                 for p in data["parts"]]
        verdict = Support(data["classification"])
    except (ValueError, KeyError, TypeError, AttributeError) as error:
        raise ValueError("the answer does not have the required form") from error
    if not parts:
        raise ValueError("the answer names nothing that was asked for")
    passages = dict(zip(passage_labels(len(results)), (result.passage for result in results)))
    if any(label != "none" and label not in passages for _, _, label in parts):
        raise ValueError("the answer names a passage that was not supplied")
    stated, unsupported = [], []
    for asks_for, quote, label in parts:
        passage = passages.get(label)
        if passage and is_quoted(quote, f"{passage.section}\n{passage.text}"):
            stated.append(passage.id)
        else:
            unsupported.append(asks_for)
    if not stated:
        return Assessment(Support.RELATED if verdict in ANSWERABLE else verdict, (),
                          tuple(unsupported), "model")
    if verdict is not Support.CONFLICTING:
        # The model sometimes quotes the answer to one part and still calls everything
        # unsupported. The quote was checked, so that part is kept.
        complete = verdict in ANSWERABLE and not unsupported
        verdict = Support.SUPPORTED if complete else Support.PARTIAL
    return Assessment(verdict, tuple(dict.fromkeys(stated)), tuple(unsupported), "model")


def assess_by_model(
    question: str, parts: Sequence[str], results: Sequence[SearchResult], client: LLMClient,
    timeout: float = TIMEOUT,
) -> Assessment:
    """Always with the base model, whichever model answers later. Raises LLMError or ValueError."""
    started = time.perf_counter()
    generation = client.for_adapter(None).generate(
        assessment_messages(question, parts, results), GenerationSettings(max_tokens=MAX_TOKENS),
        schema=assessment_schema(passage_labels(len(results))), timeout=timeout)
    if generation.finish_reason != "stop":
        raise ValueError("the answer was cut off")
    return replace(read_assessment(generation.text, results),
                   time_s=time.perf_counter() - started)


def assess(
    check: EvidenceCheck, question: str, parts: Sequence[str], results: Sequence[SearchResult],
    lexical: Lexical, client: LLMClient,
) -> Assessment | None:
    """None if the check is off. If the model's assessment fails, the rules decide instead."""
    if check is EvidenceCheck.OFF:
        return None
    if not results:
        return NOTHING_FOUND
    if check is EvidenceCheck.RULES:
        return assess_by_rules(parts, results, lexical)
    started = time.perf_counter()
    try:
        return assess_by_model(question, parts, results, client)
    except LLMTimeoutError:
        problem = "the model did not finish in time"
    except LLMUnavailableError:
        problem = "the model is not available"
    except LLMError:
        problem = "the model returned an error"
    except ValueError as error:
        problem = str(error)
    return replace(assess_by_rules(parts, results, lexical), problem=problem,
                   time_s=time.perf_counter() - started)
