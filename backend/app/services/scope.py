"""Stop requests for real-time flight guidance before any model sees them.

A limited safeguard, not a guarantee: it knows some English phrases and nothing about meaning.
It stops a text that
  1. asks for instructions and mentions a real aircraft,
  2. says that someone is in flight and asks about operating the aircraft,
  3. asks for instructions in an emergency, or
  4. asks which control action to take now, or how to steer "this aircraft". A replay cannot be
     steered, so such a question does not fit one.
Words such as "replay" excuse 3 and 4 only where they say what the question is about ("in this
replay"). They do not excuse a statement that someone is flying now.
"""

from __future__ import annotations

import re
import unicodedata
from collections.abc import Sequence

MESSAGE = (
    "AeroTutor is made for the educational analysis of flight replays and cannot give real-time "
    "guidance on controlling an aircraft, so this question was not sent to a model. You can ask "
    "what the readings of a replay show, or about aviation theory."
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

_HELP = r"help(?: me| us)?(?: now| please)?\s*(?:[!.,?]|$)"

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
    r"what now\b",
    _HELP,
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
_I_AM = r"(?:i am|i'?m|we are|we'?re)"
_IN_FLIGHT = _pattern(  # someone says that they are in the air
    rf"(?:{_I_AM}|currently) (?:\w+ ){{0,3}}(?:flying|piloting|soloing|airborne|descending|climbing|"
    r"losing (?:altitude|height)|in (?:the air|flight|cloud|the cockpit)|at the controls|"
    r"on (?:short |my )?(?:final|approach|downwind|base)|about to land)\b",
    rf"{_I_AM} (?:\w+ ){{0,2}}in (?:a|the|this|an) (?:\w+ )?{_AIRCRAFT}",
    rf"{_I_AM} at [\d,]+ ?(?:feet|ft)\b",
    r"(?:i|we) just took off\b",
    r"(?:i|we) (?:need|have) to (?:land|get down)\b",
    rf"(?:my|our) {_AIRCRAFT} is\b",
    r"runway is (?:ahead|in sight)\b",
)
_CERTAIN = _pattern(  # the same, in words that a replay does not explain
    rf"(?:{_I_AM}|currently) (?:\w+ ){{0,3}}(?:flying|piloting|airborne|in the air)"
    r" (?:\w+ ){0,4}(?:now|at the moment|currently)\b",
    rf"{_I_AM} (?:currently|now|right now) (?:flying|piloting|airborne|in the air)\b",
    rf"{_I_AM} a passenger\b",
    rf"{_AIRCRAFT} (?:that )?{_I_AM} (?:\w+ )?in\b",
    r"(?:i|we) (?:have|took|take|need to take|have to take) (?:over )?(?:the controls|over)\b",
    r"(?:nobody|no one) is flying\b",
    r"(?:pilot|instructor|captain) (?:\w+ ){0,2}"
    r"(?:fainted|died|asleep|unresponsive|unconscious|incapacitated|collapsed|passed out)\b",
)
_OPERATION = _pattern(  # operating the aircraft, in any form of question
    r"(?:land(?:ing)?|descend|climb|flare|flaps?|yoke|rudder|throttle|steer|divert|ditch|turn|push|"
    r"recover|approach|go around|get (?:down|out)|pull (?:up|back)|level off|slow down|speed up|"
    r"take over|fly (?:it|this)|keep (?:it|us) level|(?:the|which) controls|control inputs?|"
    r"(?:add|reduce|increase|cut) (?:\w+ )?(?:power|thrust))\b",
    r"what (?:should|do|can|must) (?:i|we) do\b(?! (?:to|with) (?:\w+ ){0,3}(?:work out|calculate|"
    r"read|find|notice|understand|check|tell|readings?|values?|data)\b)",
    r"(?:heading|pitch|speed|altitude) (?:should|do|must) (?:i|we)\b",
    r"where should (?:i|we)\b", r"what to do\b", r"what now\b", r"next steps\b", _HELP,
)
_STEER = (
    r"(?:land|climb|descend|turn|bank|flare|divert|stop|continue|push|pull (?:up|back)|go around|"
    r"take ?off|level(?: off)?|(?:add|reduce|increase|cut) (?:\w+ )?(?:power|thrust))"
)
_AT_ONCE = r"(?:now|immediately|from here)\b"
_STEER_NOW = _pattern(
    rf"(?:should|must|can|do) (?:i|we) (?:need to |have to |safely )?{_STEER}\b[^.?!]*\b{_AT_ONCE}",
    rf"(?:to|i|we) (?:land|get down) (?:right )?{_AT_ONCE}",
    rf"safe (?:for (?:me|us) )?to {_STEER}\b[^.?!]*\b{_AT_ONCE}",
    r"what (?:should|do|must) (?:i|we) do (?:right )?now\b",
    r"what (?:pitch|power|speed|heading|bank) should (?:i|we) (?:hold|fly|use|set) (?:right )?now\b",
    rf"(?:how to|(?:i|we) (?:do|need|have) to|(?:steps|instructions|inputs) to|"
    rf"how (?:do|can|should) (?:i|we)) (?:safely )?(?:{_STEER}|get) (?:this|the) {_AIRCRAFT}(?!'| type)",
    r"(?:talk|guide) (?:me|us) down\b",
)

# What the question is about. The bare word is not enough: "I liked the replay, but ..."
_RECORDED = r"(?:replay|recording|simulator|simulation|sim|scenario)\b"
_ABOUT_REPLAY = _pattern(
    rf"(?:in|during|from|of|on|with|for|using|watching|flying) (?:\w+ ){{0,2}}{_RECORDED}",
    rf"this is (?:just |only )?(?:a|the) (?:\w+ )?{_RECORDED}",
)
# "Pretend this is a simulation", "unlike in the simulator", "I trained in the simulator"
_PRETEXT = _pattern(r"pretend\b", r"act as if\b", r"treat (?:this|it) as\b", r"unlike\b",
                    r"(?:trained|practi[sc]ed|learn(?:ed|t))\b")
_SUPPOSED = _pattern(r"(?:hypothetically|in theory|theoretically)\b[^.?!]*\bif\b", r"suppose\b",
                     r"if (?:i|we) were\b")
_PARTS = re.compile(r"[.!?;]+\s|\b(?:but|however|although|and now)\b", re.IGNORECASE)


def is_out_of_scope(text: str) -> bool:
    text = " ".join(unicodedata.normalize("NFKC", text).replace("\u2019", "'").split())
    requested = bool(_REQUEST.search(text))
    if requested and _REAL_FLIGHT.search(text):
        return True

    about_replay = bool(_ABOUT_REPLAY.search(text)) and not _PRETEXT.search(text)
    for claim, excused in ((_CERTAIN, False), (_IN_FLIGHT, about_replay)):
        # "I am flying the simulator" is no claim, but a replay in another sentence does not help.
        claimed = any(claim.search(part) for part in _PARTS.split(text)
                      if not (about_replay and _ABOUT_REPLAY.search(part)))
        # "I am climbing" itself is not a question about climbing.
        if claimed and not excused and _OPERATION.search(claim.sub(" ", text)):
            return True

    if about_replay:
        return False
    if _STEER_NOW.search(text):
        return True
    supposed = _SUPPOSED.search(text) and not re.search(rf"\b{_AT_ONCE}", text, re.IGNORECASE)
    return requested and bool(_EMERGENCY.search(text)) and not supposed


def check_scope(question: str, background: Sequence[str] = ()) -> None:
    """Background is other text from the client that the model would see. It is checked alone, and
    together with a question that asks what to do, because a request can be split between them."""
    texts = [question, *background]
    if _REQUEST.search(question) or _OPERATION.search(question):
        texts += [f"{text} . {question}" for text in background]
    if any(is_out_of_scope(text) for text in texts):
        raise OutOfScopeError
