"""The observable state of a scenario at one position in the replay.

The state depends only on the scenario and the position, so the same inputs
always give the same state. Later observations are cut off before anything is
calculated.
"""

from __future__ import annotations

from collections.abc import Sequence
from dataclasses import dataclass

from backend.app.simulation.analysis import SpanAnalysis, analyse_span
from backend.app.simulation.events import Event, detect_events
from backend.app.simulation.scenario import Observation, Scenario

# Seconds for sources with times, observations for sources without.
SPANS = (10, 30, 60)
HISTORY_ROWS = 6


class PositionError(ValueError):
    """The position lies outside the scenario."""


@dataclass(frozen=True)
class Snapshot:
    scenario_id: str
    position: int
    last_position: int
    timed: bool
    current: Observation
    history: tuple[Observation, ...]  # earlier observations, oldest first, evenly spread
    spans: tuple[SpanAnalysis, ...]  # changes up to now, shortest first
    events: tuple[Event, ...]  # for display only; never sent to the model


def _span_start(past: Sequence[Observation], length: float, timed: bool) -> int | None:
    """Position of the latest observation that is at least `length` before the last one."""
    now = past[-1]
    for position in range(len(past) - 1, -1, -1):
        distance = (now.time_s - past[position].time_s if timed
                    else now.index - past[position].index)
        if distance >= length:
            return position
    return None


def take_snapshot(scenario: Scenario, position: int) -> Snapshot:
    if not 0 <= position < len(scenario.observations):
        raise PositionError(
            f"Position must be from 0 to {len(scenario.observations) - 1}, not {position}.")
    past = scenario.observations[:position + 1]

    starts = [start for length in SPANS
              if (start := _span_start(past, length, scenario.timed)) is not None]
    if len(starts) < len(SPANS) and position > 0 and 0 not in starts:
        starts.append(0)  # less history than the next span: use everything there is
    window = past[starts[-1]:-1] if starts else ()
    if len(window) > HISTORY_ROWS:
        step = len(window) / HISTORY_ROWS
        window = [window[int(number * step)] for number in range(HISTORY_ROWS)]
    return Snapshot(
        scenario_id=scenario.id,
        position=position,
        last_position=len(scenario.observations) - 1,
        timed=scenario.timed,
        current=past[-1],
        history=tuple(window),
        spans=tuple(analyse_span(past[start:]) for start in starts),
        events=tuple(detect_events(past)),
    )
