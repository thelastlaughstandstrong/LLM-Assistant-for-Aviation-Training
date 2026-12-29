"""Exact calculations on telemetry. Nothing is estimated or filled in."""

from __future__ import annotations

from collections.abc import Sequence
from dataclasses import dataclass

from backend.app.simulation.scenario import VARIABLES, Observation

# A larger step between two headings could be a turn either way.
MAX_HEADING_STEP = 90.0


@dataclass(frozen=True)
class Change:
    variable: str
    start: float | None
    end: float | None
    difference: float | None  # for headings: positive is a turn to the right
    direction: str | None  # "increase", "decrease", "no change", "right", "left"
    reason: str | None  # why no difference was calculated


@dataclass(frozen=True)
class SpanAnalysis:
    """Changes between two observations."""

    start_index: int
    end_index: int
    elapsed_s: float | None
    longest_gap_s: float | None
    changes: tuple[Change, ...]
    average_altitude_rate_fpm: float | None


def heading_difference(start: float, end: float) -> float:
    """Smallest turn from one heading to another, from -180 (excluded) to 180 degrees."""
    difference = (end - start) % 360
    return difference - 360 if difference > 180 else difference


def total_turn(headings: Sequence[float]) -> float | None:
    """Add the small turns between neighbouring headings, so that a turn of more than
    180 degrees is counted correctly. None if any step is too large to be clear."""
    steps = [heading_difference(a, b) for a, b in zip(headings, headings[1:])]
    if any(abs(step) > MAX_HEADING_STEP for step in steps):
        return None
    return sum(steps)


def analyse_span(observations: Sequence[Observation]) -> SpanAnalysis:
    """Compare the first and last of these observations."""
    first, last = observations[0], observations[-1]
    changes = []
    for variable in VARIABLES:
        key = variable.key
        start, end = first.values[key], last.values[key]
        difference = direction = reason = None
        if end is None:
            reason = "current value not available"
        elif start is None:
            reason = "earlier value not available"
        elif last.last_updated.get(key) is not None:
            reason = "current value was not refreshed"
        elif first.last_updated.get(key) is not None:
            reason = "earlier value was not refreshed"
        elif key == "heading_deg":
            known = [o.values[key] for o in observations if o.values[key] is not None]
            difference = total_turn(known)
            if difference is None:
                reason = "heading steps are too large to know the direction of turn"
            else:
                rounded = round(difference)
                direction = "right" if rounded > 0 else "left" if rounded < 0 else "no change"
        else:
            # Subtract the rounded values, so the result matches the values on display.
            difference = round(round(end, variable.decimals) - round(start, variable.decimals),
                               variable.decimals)
            direction = ("increase" if difference > 0 else
                         "decrease" if difference < 0 else "no change")
        changes.append(Change(key, start, end, difference, direction, reason))

    elapsed = gap = None
    times = [o.time_s for o in observations]
    if len(times) > 1 and all(time is not None for time in times):
        elapsed = times[-1] - times[0]
        gap = max(b - a for a, b in zip(times, times[1:]))
    altitude = next(change for change in changes if change.variable == "altitude_ft")
    rate = None
    if elapsed and altitude.difference is not None:
        rate = (altitude.end - altitude.start) / elapsed * 60
    return SpanAnalysis(first.index, last.index, elapsed, gap, tuple(changes), rate)
