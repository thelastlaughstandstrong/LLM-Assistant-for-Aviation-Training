"""Recognise questions about how to operate an aircraft, such as recovering from a spin.

Chapter 8 explains instruments. It does not teach manoeuvres or emergency procedures, and a small
model answers such questions from memory, sometimes dangerously wrong. So no model is asked.
This works without the handbook search and without the check of the evidence, and does not depend on
either of them. It is separate from scope.py, which stops requests for guidance during a real
flight. Like scope.py it knows some English phrases only: other wordings get through.
"""

from __future__ import annotations

import re

from backend.app.services.routing import parts_of, pieces

MESSAGE = (
    "AeroTutor does not explain how to fly manoeuvres or emergency procedures. Its handbook "
    "chapter, Chapter 8 (Flight Instruments), does not cover them, so this question was not sent "
    "to a model. Ask a flight instructor, or read the Airplane Flying Handbook and the aircraft's "
    "own manual. You can ask about the readings of a replay, or how the flight instruments work."
)


class ProcedureError(Exception):
    """The question asks how to operate an aircraft."""


def _any(*parts: str) -> re.Pattern[str]:
    return re.compile(r"\b(?:" + "|".join(parts) + r")\b", re.IGNORECASE)


_MANOEUVRE = (
    r"(?:stall(?:s|ed|ing)?|spins?|spinning|spirals?|dives?|diving|upsets?|unusual attitudes?|"
    r"land(?:s|ed|ing|ings)?|touch ?down|flare|(?<!before )take ?-?offs?|taking off|go-? ?around|ditch(?:ing)?|"
    r"glid(?:e|ing)|final approach|approach to land|traffic pattern|crosswinds?|short[- ]field|"
    r"soft[- ]field|slow flight|steep turns?|chandelles?|lazy eights?|wake turbulence|"
    r"wind ?shear|engine (?:failure|fire|fails?|quits?|stops?)|failed engine|restart(?:ing)?|"
    r"level(?:l?ing)? off|control (?:of )?(?:the|an?|my) (?:aircraft|airplane|plane)|"
    r"directional control|forced|emergency|emergencies|cabin fire|electrical fire)"
)
_PILOT = r"(?:i|we|you|one|(?:(?:the|a|an|my|student|airline) )*(?:pilots?|students?|crew))"
_HOW = _any(
    rf"how (?:do|does|can|could|should|would|must) {_PILOT}", r"how to",
    r"what (?:should|must|do|does|can) .{0,40}\bdo",
    r"what (?:is|are) the (?:\w+ ){0,3}(?:steps?|procedures?|techniques?|actions?|way|method)",
    r"(?:steps|procedures?|techniques?|checklists?|instructions?) (?:for|to|of|after|during|when)",
    r"(?:explain|describe|teach|tell|show|walk|talk) (?:me |us )?(?:through |about )?"
    r"(?:how to|how the pilot|the steps|to)",
    rf"(?:which|what) (?:\w+ ){{0,3}}(?:should|must|do) {_PILOT}",
    r"(?:which|what) (?:control |rudder |power )?(?:inputs?|controls?|flaps?|flap setting)",
    rf"^(?:should|must) {_PILOT}", r"(?:which|what) comes first",
)
_DONE = re.compile(rf"\b{_MANOEUVRE}\b", re.IGNORECASE)
_RECOVER = _any(
    rf"(?:recover(?:y|ing)?|escape|exit|get(?:ting)? out|pull(?:ing)? out)\b.{{0,40}}\b{_MANOEUVRE}",
    rf"{_MANOEUVRE} recover(?:y|ies)", 
    rf"^how (?:is|are) (?:an? )?{_MANOEUVRE} (?:\w+ )?(?:recovered|stopped|performed|flown)",
)
# What an instrument shows in a manoeuvre is explained in the chapter.
_INSTRUMENT = _any(
    r"(?:what|which|how) (?:does|do|would|will|can|is|are) (?:the |an? |my )?(?:\w+ ){0,3}"
    r"(?:altimeters?|indicators?|compass(?:es)?|gyros?|instruments?|coordinator|inclinometer|ball|"
    r"needle|arc|marks?|markings?|vsi|asi|readings?|displays?|speeds?|altitude|pressure)",
    r"(?:indicator|altimeter|compass|coordinator|instruments?|display) (?:\w+ ){0,2}"
    r"(?:show|shows|read|reads|indicate|indicates|behave|behaves|react|reacts)",
)
# Questions about understanding something, and about what happened in the replay.
_UNDERSTAND = _any(
    rf"how (?:do|does|can|could|would) {_PILOT} (?:tell|see|read|recogni[sz]e|notice|calculate|"
    r"work out|know (?!(?:when|how) to\b)\w+)",
    r"^(?:when |where |how \w+ )?(?:did|was|were|has|have|had|am|are|is)",
    r"(?:indicators?|gyros?|horizon|instruments?) (?:\w+ )?recovers?",
)


def is_procedure(text: str) -> bool:
    """Whether one part of a question asks how to fly something."""
    if _UNDERSTAND.search(text):
        return False
    return bool(_RECOVER.search(text) or _DONE.search(text) and _HOW.search(text)
                and not _INSTRUMENT.search(text))


def without_procedures(question: str) -> tuple[str, list[str]]:
    """The question without the parts that ask for a procedure, and those parts. Raises
    ProcedureError if nothing else was asked."""
    parts = pieces(question)
    removed = [part for part in parts if is_procedure(part)]
    if not removed:
        return question, []
    kept = [part for part in parts if part not in removed]
    if not any(map(parts_of, kept)):
        raise ProcedureError
    return " ".join(part if part[-1:] in ".?!;" else f"{part}?" for part in kept), removed


def check_procedures(question: str) -> None:
    """For plain chat: the whole question is refused if any part asks for a procedure."""
    if any(map(is_procedure, pieces(question))):
        raise ProcedureError
