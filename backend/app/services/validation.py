"""Simple automatic checks of an answer. They find some errors, not all.

An answer without a notice is not proven correct.
"""

from __future__ import annotations

import re
from dataclasses import dataclass


@dataclass(frozen=True)
class Notice:
    code: str
    message: str


LABEL = re.compile(r"\[((?:P\d+)(?:\s*[,;]\s*P\d+)*)\]", re.IGNORECASE)
# Any other short label in brackets, such as [V1] or [Source 2].
OTHER_LABEL = re.compile(r"\[((?!P\d+\s*[\],;])[A-Za-z][\w :.-]{0,30}\d*)\]", re.IGNORECASE)

UNITS = {
    "ft/min": r"(?:ft|feet|foot)\s*(?:/|per\s+)\s*min(?:ute)?s?\b|fpm\b",
    "ft": r"(?:ft|feet|foot)\b(?!\s*(?:/|per\b))",
    "kt": r"(?:kts?|knots?|kias)\b",
    "deg": r"(?:deg|degrees?)\b|\u00b0(?!\s*[CF]\b)",
    "s": r"(?:s|secs?|seconds?)\b",
}
NUMBER = r"(?<![\w.,])([+\-\u2212\u2013]?\d+(?:,\d{3})*(?:\.\d+)?)"


def cited_labels(answer: str) -> list[str]:
    """Labels such as P1, in order of first use."""
    labels = [label.strip().upper() for group in LABEL.findall(answer)
              for label in re.split(r"[,;]", group)]
    return list(dict.fromkeys(labels))


def quantities(text: str) -> list[tuple[str, float]]:
    """Every number that is followed by a known unit, without its sign."""
    found = []
    for unit, pattern in UNITS.items():
        for match in re.finditer(rf"{NUMBER}[\s-]*(?:{pattern})", text, re.IGNORECASE):
            digits = match[1].replace(",", "").lstrip("+-\u2212\u2013")
            found.append((unit, float(digits)))
    return found


def check_citations(answer: str, supplied: int) -> list[Notice]:
    allowed = {f"P{number}" for number in range(1, supplied + 1)}
    unknown = [label for label in cited_labels(answer) if label not in allowed]
    unknown += [label for label in OTHER_LABEL.findall(answer) if any(c.isdigit() for c in label)]
    if not unknown:
        return []
    names = ", ".join(f"[{label}]" for label in dict.fromkeys(unknown))
    return [Notice("unknown_citation",
                   f"The answer cites {names}, which was not among the supplied passages.")]


def check_numbers(answer: str, evidence: str) -> list[Notice]:
    """Numbers with a unit that appear nowhere in the question, readings or passages.

    A value may be rounded, but it must have the same unit. The model can also
    calculate a correct new number, so the notice asks the reader to check it.
    """
    known: dict[str, list[float]] = {}
    for unit, value in quantities(evidence):
        known.setdefault(unit, []).append(value)
    unmatched = []
    for unit, value in quantities(answer):
        tolerance = max(0.5, value * 0.005)
        if not any(abs(value - other) <= tolerance for other in known.get(unit, [])):
            unmatched.append(f"{value:g} {unit}")
    if not unmatched:
        return []
    return [Notice("number_not_in_evidence",
                   f"Check these values, which are not in the supplied information: "
                   f"{', '.join(dict.fromkeys(unmatched))}.")]


def check_answer(answer: str, evidence: str, passage_count: int) -> list[Notice]:
    return [*check_citations(answer, passage_count), *check_numbers(answer, evidence)]
