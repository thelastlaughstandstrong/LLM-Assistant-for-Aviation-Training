"""Request and response bodies of the API."""

from __future__ import annotations

from typing import Annotated, Any, Literal

from pydantic import BaseModel, ConfigDict, Field, StringConstraints

from backend.app.config import INSTALLATION

# Generous limits that stop abuse. Whether a prompt really fits is decided by
# counting its tokens, because characters are only a rough guide.
Text = Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=20_000)]
Question = Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=4_000)]


class StrictModel(BaseModel):
    # Unknown fields are rejected, so a client learns that, for example,
    # "model" or "server_url" cannot be set through the API.
    model_config = ConfigDict(extra="forbid")


class ChatContext(StrictModel):
    """Evidence for one question. Telemetry and retrieval will fill this later."""

    observations: Text | None = Field(
        None, description="Simulator readings as text, with units and times where known.")
    passages: list[Text] = Field(
        default_factory=list, max_length=20,
        description="Reference passages without labels. They are labelled [P1], [P2], "
                    "and so on, in this order.")


class ChatRequest(StrictModel):
    question: Question
    context: ChatContext | None = None

    model_config = ConfigDict(extra="forbid", json_schema_extra={"examples": [{
        "question": "Is the aircraft climbing or descending?",
        "context": {"observations": "Current readings\n- Altitude: 3200 ft\n"
                                    "- Vertical speed: -480 ft/min"},
    }]})


class InferenceInfo(BaseModel):
    prompt_tokens: int
    output_tokens: int
    time_to_first_token_s: float | None
    total_time_s: float


class ChatResponse(BaseModel):
    answer: str
    model: str
    finish_reason: str = Field(
        description='"stop" for a complete answer, or "length" if it was cut at the output limit.')
    inference: InferenceInfo


class ModelOption(BaseModel):
    id: Literal["E3", "E8"]
    label: str
    available: bool


class HealthResponse(BaseModel):
    status: Literal["ok", "unavailable"]
    model: str = Field(description="The configured model.")
    context_size: int | None = Field(None, description="Context length of the running model.")
    problem: str | None = Field(None, description="Error code, if the model cannot answer.")
    message: str | None = None
    installation: str = Field(INSTALLATION, description="Differs between copies of AeroTutor.")
    models: list[ModelOption] = Field(
        description="Models that /ask accepts, the default first. Empty if the model is fixed.")


class ErrorDetail(BaseModel):
    code: str
    message: str
    details: dict[str, Any] | None = None


class ErrorResponse(BaseModel):
    error: ErrorDetail
