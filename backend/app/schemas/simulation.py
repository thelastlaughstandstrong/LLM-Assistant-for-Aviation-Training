"""Request and response bodies for scenarios, replay and questions."""

from __future__ import annotations

from typing import Annotated, Literal

from pydantic import BaseModel, Field, StringConstraints

from backend.app.schemas.chat import InferenceInfo, Question, StrictModel


class VariableInfo(BaseModel):
    key: str
    label: str
    unit: str
    decimals: int


class ScenarioInfo(BaseModel):
    id: str
    title: str
    origin: Literal["recorded_flight", "recorded_simulator", "synthetic", "modified_recording"]
    aircraft_type: str
    timed: bool = Field(description="False if only the order of observations is known.")
    observations: int
    attribution: str


class ScenarioList(BaseModel):
    variables: list[VariableInfo]
    scenarios: list[ScenarioInfo]


class ObservationView(BaseModel):
    index: int
    time_s: float | None
    values: dict[str, float | None]
    last_updated: dict[str, int] = Field(
        description="For a value that was not refreshed: the observation that measured it.")


class ChangeView(BaseModel):
    variable: str
    difference: float | None
    direction: str | None
    reason: str | None


class SpanView(BaseModel):
    start_index: int
    end_index: int
    elapsed_s: float | None
    average_altitude_rate_fpm: float | None
    changes: list[ChangeView]


class EventView(BaseModel):
    title: str
    description: str
    index: int


class StateView(BaseModel):
    """Everything the page shows for one position in the replay."""

    scenario_id: str
    position: int
    last_position: int
    timed: bool
    seconds_to_next: float | None = Field(description="Recorded time until the next observation.")
    current: ObservationView
    history: list[ObservationView]
    changes: list[SpanView]
    events: list[EventView] = Field(description="For display. Never sent to the model.")


class AskRequest(StrictModel):
    scenario_id: Annotated[str, StringConstraints(pattern=r"^[a-z0-9-]{1,60}$")]
    position: int = Field(ge=0, description="The observation shown when the question was asked.")
    question: Question
    model: Literal["E3", "E8"] | None = Field(
        None, description="Which model answers. Without it, the default does.")


class SourceView(BaseModel):
    label: str
    cited: bool
    document: str
    chapter: str
    section: str
    pages: str
    text: str
    score: float


class NoticeView(BaseModel):
    code: str
    message: str


class DiagnosticsView(BaseModel):
    """How the handbook was used. Nothing here is a probability that the answer is right."""

    route: Literal["telemetry", "handbook", "combined", "outside"] | None
    search_method: Literal["hybrid", "bm25", "none"]
    search_problem: str | None = Field(description="Why the preferred search was not used.")
    evidence: Literal["supported", "partial", "conflicting", "related_only", "missing"] | None = (
        Field(description="Null if the passages were not checked."))
    evidence_method: Literal["search", "rules", "model"] | None
    evidence_problem: str | None = Field(description="Why the preferred check was not used.")
    evidence_time_s: float


class AskResponse(BaseModel):
    answer: str
    model: str = Field(description="Technical name of the model that wrote this answer.")
    model_label: str = Field(description="The same model, as the page shows it.")
    finish_reason: str
    snapshot: StateView
    retrieval_enabled: bool
    telemetry_context: Literal["none", "current", "history"]
    sources: list[SourceView]
    omitted_passages: int
    notices: list[NoticeView] = Field(description="Problems found in the answer by code.")
    reading_notes: list[str] = Field(
        description="Missing, old or opposing readings, found by code. The model is not told.")
    retrieval_time_s: float
    diagnostics: DiagnosticsView
    inference: InferenceInfo
