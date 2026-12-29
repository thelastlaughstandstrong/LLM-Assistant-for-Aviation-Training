"""Two simple rules that mark moments worth discussing in training.

They describe patterns in simulated or recorded readings. They do not detect
faults, and they are not warnings. Both count observations instead of seconds,
so they also work for sources without timestamps. The thresholds are teaching
choices, not aviation limits.
"""

from __future__ import annotations

from collections.abc import Callable, Sequence
from dataclasses import dataclass

from backend.app.simulation.scenario import Observation

STEADY_OBSERVATIONS = 10
STEADY_RANGE_FT = 30
EARLIER_OBSERVATIONS = 30
EARLIER_CHANGE_FT = 200
OPPOSITE_CHANGE_FT = 30
OPPOSITE_RATE_FPM = 200


@dataclass(frozen=True)
class Event:
    code: str
    title: str
    description: str
    index: int  # first observation at which the rule was met


def fresh(observations: Sequence[Observation], key: str) -> list[float] | None:
    """All values, or None if any is missing or was not refreshed."""
    values = [o.values[key] for o in observations]
    if any(v is None for v in values) or any(key in o.last_updated for o in observations):
        return None
    return values


def levelled_off(past: Sequence[Observation]) -> bool:
    """Altitude is steady now, after a clear climb or descent."""
    needed = STEADY_OBSERVATIONS + EARLIER_OBSERVATIONS
    altitudes = fresh(past[-needed:], "altitude_ft") if len(past) >= needed else None
    if altitudes is None:
        return False
    recent = altitudes[-STEADY_OBSERVATIONS:]
    earlier_change = abs(recent[0] - altitudes[0])
    return max(recent) - min(recent) <= STEADY_RANGE_FT and earlier_change >= EARLIER_CHANGE_FT


def opposite_vertical_speed(past: Sequence[Observation]) -> bool:
    """Altitude moves one way while the vertical speed always shows the other."""
    if len(past) < STEADY_OBSERVATIONS:
        return False
    window = past[-STEADY_OBSERVATIONS:]
    altitudes, rates = fresh(window, "altitude_ft"), fresh(window, "vertical_speed_fpm")
    if altitudes is None or rates is None:
        return False
    change = altitudes[-1] - altitudes[0]
    return ((change <= -OPPOSITE_CHANGE_FT and min(rates) >= OPPOSITE_RATE_FPM)
            or (change >= OPPOSITE_CHANGE_FT and max(rates) <= -OPPOSITE_RATE_FPM))


RULES: tuple[tuple[str, str, str, Callable[[Sequence[Observation]], bool]], ...] = (
    ("level_off", "Level-off",
     "Altitude became steady after a climb or descent.", levelled_off),
    ("opposite_vertical_speed", "Altitude and vertical speed differ",
     "Altitude changed in the opposite direction to the vertical speed reading.",
     opposite_vertical_speed),
)


def detect_events(past: Sequence[Observation]) -> list[Event]:
    """Events up to the last given observation, in order of appearance.

    Each rule at one observation sees only that observation and earlier ones.
    """
    events = []
    for code, title, description, rule in RULES:
        active = False
        for end in range(1, len(past) + 1):
            now = rule(past[:end])
            if now and not active:
                events.append(Event(code, title, description, past[end - 1].index))
            active = now
    return sorted(events, key=lambda event: event.index)
