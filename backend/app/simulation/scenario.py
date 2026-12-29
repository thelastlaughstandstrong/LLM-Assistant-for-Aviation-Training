"""The common telemetry format, and strict loading of scenario files.

A scenario is a short, ordered list of observations. The same format holds
recorded flights, simulator recordings, synthetic data and modified recordings.
"""

from __future__ import annotations

import json
import math
from collections.abc import Mapping
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

FORMAT_VERSION = 1


@dataclass(frozen=True)
class Variable:
    key: str
    label: str
    unit: str
    decimals: int
    minimum: float
    maximum: float


# The six core variables. The limits only catch corrupt data or wrong units.
VARIABLES = (
    Variable("altitude_ft", "Altitude", "ft", 0, -2000, 60000),
    Variable("airspeed_kt", "Indicated airspeed", "kt", 0, 0, 500),
    Variable("vertical_speed_fpm", "Vertical speed", "ft/min", 0, -20000, 20000),
    Variable("pitch_deg", "Pitch", "deg", 1, -90, 90),
    Variable("roll_deg", "Roll", "deg", 1, -180, 180),
    Variable("heading_deg", "Heading", "deg", 0, 0, 360),
)
KEYS = tuple(variable.key for variable in VARIABLES)
ORIGINS = ("recorded_flight", "recorded_simulator", "synthetic", "modified_recording")
TIME_BASES = ("recorded_timestamp", "simulator_time", "synthetic_time", "index_only")
PARTITIONS = ("development", "training", "validation", "held_out")


class ScenarioError(ValueError):
    """The scenario file breaks the common format."""


@dataclass(frozen=True)
class Observation:
    index: int
    time_s: float | None  # seconds since the first observation, or None if unknown
    values: Mapping[str, float | None]  # None means not available
    # For a value that was not refreshed: index of the observation that measured it.
    last_updated: Mapping[str, int] = field(default_factory=dict)


@dataclass(frozen=True)
class Scenario:
    id: str
    title: str
    origin: str
    partition: str
    aircraft_type: str
    time_basis: str
    source: Mapping[str, Any]  # provenance; never shown to the model
    observations: tuple[Observation, ...]

    @property
    def timed(self) -> bool:
        return self.time_basis != "index_only"


def parse_scenario(data: Mapping[str, Any]) -> Scenario:
    def require(condition: bool, message: str) -> None:
        if not condition:
            raise ScenarioError(f"{data.get('id', '?')}: {message}")

    require(data.get("format_version") == FORMAT_VERSION, "unknown format version")
    for name, allowed in (("origin", ORIGINS), ("time_basis", TIME_BASES),
                          ("partition", PARTITIONS)):
        require(data.get(name) in allowed, f"{name} must be one of {', '.join(allowed)}")
    source = data["source"]
    for name in ("dataset", "licence", "attribution", "flight_id", "duplicate_group"):
        require(bool(source.get(name)), f"source.{name} is missing")
    if data["origin"] == "modified_recording":
        require(bool(source.get("modifications")), "a modified recording must list its changes")

    require(data["columns"] == ["time_s", *KEYS], "unexpected columns")
    require(len(data["rows"]) > 0, "no observations")
    held: Mapping[str, Mapping[str, int]] = data.get("last_updated", {})
    observations = []
    previous_time = -math.inf
    for index, row in enumerate(data["rows"]):
        require(len(row) == len(data["columns"]), f"row {index} has the wrong length")
        time_s, *numbers = row
        if data["time_basis"] == "index_only":
            require(time_s is None, f"row {index} has a time, but the source has none")
        else:
            require(isinstance(time_s, (int, float)) and math.isfinite(time_s),
                    f"row {index} has no valid time")
            require(time_s > previous_time, f"time does not increase at row {index}")
            previous_time = time_s
        values = dict(zip(KEYS, numbers))
        for variable in VARIABLES:
            value = values[variable.key]
            require(value is None or (isinstance(value, (int, float)) and math.isfinite(value)
                                      and variable.minimum <= value <= variable.maximum),
                    f"{variable.key} is not plausible at row {index}: {value!r}")
        updated = {key: int(old) for key, old in held.get(str(index), {}).items()}
        for key, old in updated.items():
            require(key in KEYS and 0 <= old < index, f"invalid last_updated at row {index}")
            require(values[key] is not None and values[key] == observations[old].values[key],
                    f"{key} at row {index} differs from the value it repeats")
        observations.append(Observation(index, time_s, values, updated))
    return Scenario(
        id=data["id"], title=data["title"], origin=data["origin"],
        partition=data["partition"], aircraft_type=data["aircraft_type"],
        time_basis=data["time_basis"], source=source, observations=tuple(observations),
    )


def load_scenario(path: Path) -> Scenario:
    try:
        return parse_scenario(json.loads(Path(path).read_text("utf-8")))
    except (KeyError, TypeError, json.JSONDecodeError) as error:
        raise ScenarioError(f"{Path(path).name}: {error!r}") from error


def load_scenarios(folder: Path, partition: str = "development") -> dict[str, Scenario]:
    """Load a folder for the application. A file from another partition is an error."""
    scenarios: dict[str, Scenario] = {}
    for path in sorted(Path(folder).glob("*.json")):
        scenario = load_scenario(path)
        if scenario.partition != partition:
            raise ScenarioError(f"{path.name} belongs to the {scenario.partition} partition")
        if scenario.id in scenarios:
            raise ScenarioError(f"duplicate scenario id {scenario.id}")
        scenarios[scenario.id] = scenario
    return scenarios
