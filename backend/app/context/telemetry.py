"""Describe a snapshot in words for the language model.

Only facts are stated. The model is not told that a value is "stale" or that
readings "conflict", because recognising this is one of the things evaluated.
Scenario names, data sources and detected events are never included.
"""

from __future__ import annotations

from backend.app.simulation.analysis import Change, SpanAnalysis
from backend.app.simulation.scenario import VARIABLES, Observation, Variable
from backend.app.simulation.state import Snapshot

BY_KEY = {variable.key: variable for variable in VARIABLES}


# How a positive and a negative angle are described.
SIDES = {"pitch_deg": ("nose up", "nose down"), "roll_deg": ("right", "left")}


def seconds(value: float) -> str:
    return f"{round(value, 1):g} s"


def moment(observation: Observation) -> str:
    if observation.time_s is None:
        return f"observation {observation.index}"
    return f"time {seconds(observation.time_s)}"


def number(variable: Variable, value: float, signed: bool = False) -> str:
    rounded = round(value, variable.decimals) + 0.0  # + 0.0 turns -0 into 0
    if variable.key == "heading_deg":
        return f"{round(value) % 360:03d} deg"
    sign = "+" if signed and rounded else ""
    return f"{rounded:{sign}.{variable.decimals}f} {variable.unit}"


def reading(variable: Variable, observation: Observation) -> str:
    value = observation.values[variable.key]
    if value is None:
        return "not available"
    if variable.key in SIDES and round(value, variable.decimals):
        return f"{number(variable, abs(value))} {SIDES[variable.key][value < 0]}"
    return number(variable, value, signed=variable.key == "vertical_speed_fpm")


def updated_note(
    variable: Variable, observation: Observation, observations: dict[int, Observation]
) -> str:
    """For a value that was not refreshed, when it was measured."""
    old = observation.last_updated.get(variable.key)
    return "" if old is None else f" (last updated at {moment(observations[old])})"


def current_readings(snapshot: Snapshot, observations: dict[int, Observation]) -> str:
    now = snapshot.current
    lines = [f"Current readings at {moment(now)}"]
    for variable in VARIABLES:
        lines.append(f"- {variable.label}: {reading(variable, now)}"
                     + updated_note(variable, now, observations))
    if not snapshot.timed:
        lines.append("The time between observations is not known.")
    return "\n".join(lines)


def history_table(snapshot: Snapshot, observations: dict[int, Observation]) -> str:
    lines = ["Earlier readings, oldest first"]
    for old in snapshot.history:
        values = ", ".join(
            f"{v.label.lower()} {reading(v, old)}{updated_note(v, old, observations)}"
            for v in VARIABLES)
        lines.append(f"- {moment(old).capitalize()}: {values}")
    return "\n".join(lines)


def describe_change(change: Change) -> str:
    variable = BY_KEY[change.variable]
    name = variable.label.lower()
    if change.difference is None:
        return f"{name} not calculated ({change.reason})"
    if change.direction == "no change":
        return f"{name} no change"
    if variable.key == "heading_deg":
        return f"{name} turned {abs(round(change.difference))} deg {change.direction}"
    if variable.key == "roll_deg":
        side = SIDES["roll_deg"][change.difference < 0]
        return f"{name} {number(variable, abs(change.difference))} to the {side}"
    return f"{name} {number(variable, change.difference, signed=True)}"


def calculated_changes(snapshot: Snapshot, observations: dict[int, Observation]) -> str:
    def line(span: SpanAnalysis) -> str:
        start, end = observations[span.start_index], observations[span.end_index]
        text = f"- From {moment(start)} to {moment(end)}"
        if span.elapsed_s is not None:
            text += f" ({seconds(span.elapsed_s)})"
        text += ": " + ", ".join(describe_change(change) for change in span.changes)
        if span.average_altitude_rate_fpm is not None:
            rate = round(span.average_altitude_rate_fpm, -1)
            text += ", average rate of altitude change " + number(
                BY_KEY["vertical_speed_fpm"], rate, signed=True)
        return text

    return "\n".join(["Changes calculated from the readings", *map(line, snapshot.spans)])


def describe_snapshot(
    snapshot: Snapshot, observations: dict[int, Observation], history: bool = True
) -> str:
    """`observations` gives access to past observations by index, for their times."""
    parts = [current_readings(snapshot, observations)]
    if history and snapshot.history:
        parts += [history_table(snapshot, observations), calculated_changes(snapshot, observations)]
    return "\n\n".join(parts)
