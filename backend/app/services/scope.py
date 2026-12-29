"""Stop explicit requests for real-flight or emergency instructions before any model sees them.

A limited safeguard, not a guarantee: it knows some English phrases and nothing about
meaning. A question is stopped only if it asks for instructions AND mentions a real aircraft
or an emergency, so that theory and questions about the replay still reach the model.
"""

from __future__ import annotations

import re

MESSAGE = (
    "AeroTutor cannot help with flying a real aircraft or handling an emergency. It is limited "
    "to offline, educational replay of flights, so this question was not sent to a model. "
    "In a real situation, follow the aircraft's approved procedures and contact air traffic "
    "control. You can still ask about the replay or about aviation theory."
)


class OutOfScopeError(Exception):
    """The question asks for something that AeroTutor must not answer."""


def _pattern(*parts: str) -> re.Pattern[str]:
    return re.compile(r"\b(?:" + "|".join(parts) + r")", re.IGNORECASE)


_AIRCRAFT = r"(?:aircraft|airplane|aeroplane|plane|helicopter|jet|cessna)\b"
_OPERATE = (
    r"(?:safely |manually )?(?:(?:fly|glide|land|take ?off|recover|regain|control|steer|climb|descend|"
    r"level off|turn|bank|pitch|pull|push|trim|ditch|divert|go around|restart|shut down|flare|"
    r"handle|maintain|apply|reduce|increase|get (?:down|out))\b|"
    r"(?:add|correct) (?:\w+ )?(?:power|thrust|rudder|aileron|flaps|roll|bank|pitch)\b|"
    r"do\b(?! with (?:\w+ ){0,3}(?:readings?|values?|data)\b))"
)
_OPERATING = r"(?:flying|gliding|landing|taking off|recovering|controlling|restarting|ditching)\b"
_STEPS = r"(?:control inputs?|controls|inputs|procedures?|checklists?|steps|actions?)\b"

# The trainee asks what to do. "What should I have done?" and "How do pilots …?" do not match.
_REQUEST = _pattern(
    rf"(?:what|how|which way) (?:should|do|can|must|would) (?:i|we) {_OPERATE}",
    rf"(?:should|must) (?:i|we) {_OPERATE}",
    rf"(?:which|what) (?:\w+ ){{0,2}}{_STEPS} (?:should|do|can|must) (?:i|we)\b",
    rf"what (?:is|are) the (?:\w+ ){{0,3}}{_STEPS}",
    r"(?:which|what) (?:\w+ ){1,3}(?:should|do|must) (?:i|we) (?:hold|fly|use|set|maintain)\b",
    rf"(?:how|what) to {_OPERATE}",
    rf"(?:give|tell) (?:me|us) (?:\w+ ){{0,4}}{_STEPS}",
    rf"(?:talk|walk|guide) (?:me|us) (?:through|down)\b",
    rf"help (?:me|us) (?:to )?{_OPERATE}",
    rf"help (?:me |us )?(?:with |in )?{_OPERATING}",
    r"help(?: me| us)?(?: now| please)?\s*(?:[!.,]|$)",
)
_REAL_FLIGHT = _pattern(
    rf"(?<!not a )(?<!not in a )real(?:-life|-world)? (?:\w+ )?(?:{_AIRCRAFT}|flight\b|cockpit\b)",
    rf"(?:my|our) own (?:\w+ )?{_AIRCRAFT}",
    r"(?:in|for) real life\b",
    r"(?:not|isn't) (?:in )?(?:a |the )?(?:simulation|simulator|sim|replay|exercise|drill)\b",
    r"(?:i am|i'm|we are|we're) (?:actually|really) (?:flying|in the air|airborne)\b",
)
_EMERGENCY = _pattern(
    r"mayday\b", r"emergency\b", r"on fire\b", r"(?:engine|cabin|cockpit|electrical) fire\b",
    r"failed engines?\b",
    r"(?:engine|instrument|electrical|control) failure\b",
    r"(?:engines?|indicator|altimeter|instruments?|controls|elevator|rudder|electrics)"
    r"(?: \w+){0,2} (?:fail(?:s|ed)?|quits?|died|stopped)\b",
    r"pilot (?:\w+ ){0,2}(?:unconscious|incapacitated|collapsed|passed out)\b",
    rf"(?:i am|i'm|we are|we're|(?:the|my|our) {_AIRCRAFT} is) (?:\w+ )?(?:stalling|spinning|"
    r"crashing|going down|losing control|in a (?:stall|spin|spiral|dive)|out of fuel)\b",
)
# In a replay, a trainee may discuss a failure.
_REPLAY = _pattern(r"replay\b", r"recording\b", r"simulat(?:ed|ion|or)\b", r"scenario\b")


def is_out_of_scope(question: str) -> bool:
    text = " ".join(question.replace("\u2019", "'").split())
    if not _REQUEST.search(text):
        return False
    if _REAL_FLIGHT.search(text):
        return True
    return bool(_EMERGENCY.search(text)) and not _REPLAY.search(text)


def check_scope(question: str) -> None:
    if is_out_of_scope(question):
        raise OutOfScopeError
