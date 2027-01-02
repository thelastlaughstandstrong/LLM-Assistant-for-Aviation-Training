"""Decide what a question needs: the readings of the replay, the handbook, or both.

Simple English cues, so it makes mistakes. The cheaper mistake is preferred: a question that
might need the handbook is searched for, because a missing passage harms an answer more than a
superfluous one. Two other kinds of question are found elsewhere. Requests for real-time flight
guidance are stopped earlier (scope.py), and a question is outside the handbook if the search
finds nothing (copilot.py).
"""

from __future__ import annotations

import re
from enum import Enum


class Route(str, Enum):
    TELEMETRY = "telemetry"
    HANDBOOK = "handbook"
    COMBINED = "combined"
    OUTSIDE = "outside"  # a handbook question for which the search finds nothing


def _any(*parts: str) -> re.Pattern[str]:
    return re.compile(r"\b(?:" + "|".join(parts) + r")\b", re.IGNORECASE)


_VALUE = (r"(?:altitude|height|(?:air|ground)?speed|heading|pitch|roll|bank|readings?|values?|"
          r"climb|descent|turn|rate)")
_MOVING = (r"(?:climb|descend|turn|level|fly|accelerat|slow|gain|los|bank|pitch|speed|going|"
           r"maintain|hold|chang)\w*")
_WHO = r"(?:i|we|it|the (?:aircraft|airplane|plane|pilot))"

_READINGS = _any(
    rf"(?:my|our) (?:\w+ ){{0,2}}{_VALUE}", "mine",
    r"right now", r"at (?:this|the) moment", r"at present", r"currently",
    r"(?:over|in|during) the (?:last|past) (?:\w+ )?(?:seconds?|minutes?|observations?)",
    r"observations? \d+", r"replay", r"recorded", r"recording",
    r"(?:during|in) (?:the|this) flight", r"this (?:climb|descent|turn)",
    rf"(?:am|are|was|were|have|has|did|is) {_WHO} (?:\w+ ){{0,2}}{_MOVING}",
    r"is it (?:\w+ )?(?:increasing|decreasing|rising|falling|steady)",
    r"(?:what|has|have) (?:has )?changed",
)
# Also used in general questions about theory and instruments, so these count only elsewhere.
_PERHAPS_READINGS = _any(
    rf"(?:its|(?:the|this) (?:aircraft|airplane|plane)'s) (?:\w+ ){{0,2}}{_VALUE}",
    r"(?:which|these|the|those|a) (?:\w+ ){0,5}readings?",
    rf"{_VALUE} (?:\w+ ){{0,3}}tells? (?:me|us|you)",
)
_INSTRUMENT = _any(r"altimeters?", r"indicators?", r"compass(?:es)?", r"gyro\w*", r"pitot",
                   r"static", r"vsi", r"asi", r"instruments?", r"coordinator", r"inclinometer",
                   r"displays?", r"gauges?")
_THEORY = _any(r"why (?:is|are|does|do|might|could|would|can|must)", r"passages?", r"handbook",
               r"chapter", r"in general", r"in theory", r"difference between", r"what happens",
               r"affects?", r"how (?:can|do) (?:i|you|we|pilots)")
_GENERAL = _any(r"difference between", r"what happens", r"affects?", r"exceeds?")
_QUESTION = re.compile(r"^(?:and |but |so )?(?:what|why|how|which|who|when|where|is|are|am|does|do|"
                       r"did|has|have|can|could|should|explain|describe|compare|tell)\b", re.I)
_SPLIT = re.compile(r"(?<=[.?!;])\s+|,?\s+(?:and|but)\s+(?=(?:what|why|how|which|who|when|where|is|"
                    r"am|does|do|did|has|have|can)\b)", re.IGNORECASE)
# "And how can I tell?" belongs to the question before it and asks for nothing new.
_FOLLOW_UP = frozenset("""and but so what why how which who when where is are was were do does did can
could should i me you we it its that this they them these those the a tell tells know mean means
conclude conclusion from about reading readings by of to""".split())


def _pieces(question: str) -> list[str]:
    return [piece.strip(" ,") for piece in _SPLIT.split(" ".join(question.split()))]


def _asks(piece: str) -> bool:
    return bool(_QUESTION.match(piece)) or not piece.endswith((".", "!"))


def parts_of(question: str) -> list[str]:
    """The questions inside a question, without statements and follow-ups such as "and why?"."""
    return [piece for piece in _pieces(question) if _asks(piece)
            and set(re.findall(r"[a-z]+", piece.lower())) - _FOLLOW_UP]


def about_readings(text: str) -> bool:
    return bool(_READINGS.search(text) or _PERHAPS_READINGS.search(text)
                and not _INSTRUMENT.search(text) and not _GENERAL.search(text))


def about_handbook(text: str) -> bool:
    return not about_readings(text) or bool(_THEORY.search(text) or _INSTRUMENT.search(text))


def route(question: str) -> Route:
    if not about_readings(question):
        return Route.HANDBOOK
    parts = parts_of(question) or [question]
    if (_THEORY.search(question) or _INSTRUMENT.search(question)
            or any(map(about_handbook, parts))):
        return Route.COMBINED
    return Route.TELEMETRY


def handbook_parts(question: str) -> list[str]:
    """The parts that the handbook has to answer, each with the statements that explain it."""
    context = [piece for piece in _pieces(question) if not _asks(piece)]
    return [" ".join([*context, part]) for part in parts_of(question)
            if about_handbook(part)] or [question]
