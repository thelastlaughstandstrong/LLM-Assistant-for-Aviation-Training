"""Endpoints for scenarios, replay and questions about a moment in a replay."""

from __future__ import annotations

from dataclasses import asdict
from typing import Annotated

from fastapi import APIRouter, Depends, Request
from starlette.exceptions import HTTPException

from backend.app.api.routes import ClientParameter, SettingsParameter
from backend.app.rag.search import HandbookSearch
from backend.app.schemas.chat import ErrorResponse, InferenceInfo
from backend.app.schemas.simulation import (
    AskRequest, AskResponse, ChangeView, DiagnosticsView, EventView, NoticeView, ObservationView, ScenarioInfo,
    ScenarioList, SourceView, SpanView, StateView, VariableInfo,
)
from backend.app.services.copilot import Configuration, ask
from backend.app.services.models import select
from backend.app.services.scope import check_scope
from backend.app.simulation.scenario import VARIABLES, Observation, Scenario
from backend.app.simulation.state import PositionError, Snapshot, take_snapshot

router = APIRouter()
NOT_FOUND = {404: {"model": ErrorResponse, "description": "Unknown scenario"},
             422: {"model": ErrorResponse, "description": "Invalid request"}}


def get_scenarios(request: Request) -> dict[str, Scenario]:
    return request.app.state.scenarios


def get_retriever(request: Request) -> HandbookSearch | None:
    return request.app.state.retriever


ScenariosParameter = Annotated[dict[str, Scenario], Depends(get_scenarios)]
RetrieverParameter = Annotated[HandbookSearch | None, Depends(get_retriever)]


def find(scenarios: dict[str, Scenario], scenario_id: str) -> Scenario:
    if scenario_id not in scenarios:
        raise HTTPException(404, "No scenario has this id.")
    return scenarios[scenario_id]


def observation_view(observation: Observation) -> ObservationView:
    return ObservationView(index=observation.index, time_s=observation.time_s,
                           values=dict(observation.values),
                           last_updated=dict(observation.last_updated))


def state_view(scenario: Scenario, snapshot: Snapshot) -> StateView:
    to_next = None
    if snapshot.timed and snapshot.position < snapshot.last_position:
        # Only the length of the step is sent, so the page can keep the recorded pace.
        following = scenario.observations[snapshot.position + 1]
        to_next = round(following.time_s - snapshot.current.time_s, 3)
    return StateView(
        scenario_id=snapshot.scenario_id, position=snapshot.position,
        last_position=snapshot.last_position, timed=snapshot.timed, seconds_to_next=to_next,
        current=observation_view(snapshot.current),
        history=[observation_view(observation) for observation in snapshot.history],
        changes=[SpanView(
            start_index=span.start_index, end_index=span.end_index, elapsed_s=span.elapsed_s,
            average_altitude_rate_fpm=span.average_altitude_rate_fpm,
            changes=[ChangeView(variable=c.variable, difference=c.difference,
                                direction=c.direction, reason=c.reason) for c in span.changes],
        ) for span in snapshot.spans],
        events=[EventView(title=e.title, description=e.description, index=e.index)
                for e in snapshot.events],
    )


def snapshot_at(scenario: Scenario, position: int) -> Snapshot:
    try:
        return take_snapshot(scenario, position)
    except PositionError as error:
        raise HTTPException(422, str(error)) from None


@router.get("/scenarios")
def list_scenarios(scenarios: ScenariosParameter) -> ScenarioList:
    return ScenarioList(
        variables=[VariableInfo(key=v.key, label=v.label, unit=v.unit, decimals=v.decimals)
                   for v in VARIABLES],
        scenarios=[ScenarioInfo(
            id=s.id, title=s.title, origin=s.origin, aircraft_type=s.aircraft_type,
            timed=s.timed, observations=len(s.observations),
            attribution=s.source["attribution"] if s.origin == "synthetic"
            else f"{s.source['attribution']} ({s.source['licence']})",
        ) for s in scenarios.values()],
    )


@router.get("/scenarios/{scenario_id}/state", responses=NOT_FOUND)
def get_state(scenario_id: str, position: int, scenarios: ScenariosParameter) -> StateView:
    """The state after `position` observations. The same request always gives the same state."""
    scenario = find(scenarios, scenario_id)
    return state_view(scenario, snapshot_at(scenario, position))


@router.post("/ask", responses={
    **NOT_FOUND,
    422: {"model": ErrorResponse, "description": "Invalid request or out of scope"},
    413: {"model": ErrorResponse, "description": "Too long for the model's context"},
    502: {"model": ErrorResponse, "description": "Unusable response from the model"},
    503: {"model": ErrorResponse, "description": "Model not available"},
    504: {"model": ErrorResponse, "description": "The model took too long"},
})
def ask_question(
    body: AskRequest, settings: SettingsParameter, client: ClientParameter,
    scenarios: ScenariosParameter, retriever: RetrieverParameter,
) -> AskResponse:
    """Answer one question about one position. Earlier questions are not remembered."""
    scenario = find(scenarios, body.scenario_id)
    snapshot_at(scenario, body.position)  # reject a wrong position before asking the model
    check_scope(body.question)
    chosen = select(client, settings.model, body.model)
    configuration = Configuration(settings.retrieval_enabled, settings.telemetry_context,
                                  evidence=settings.evidence_check)
    answer = ask(body.question, scenario, body.position, configuration, retriever,
                 settings.passage_limit, chosen.client, settings.generation())
    generation, assessment = answer.generation, answer.assessment
    return AskResponse(
        answer=generation.text, model=chosen.model, model_label=chosen.label,
        finish_reason=generation.finish_reason,
        snapshot=state_view(scenario, answer.snapshot),
        retrieval_enabled=configuration.retrieval and retriever is not None,
        telemetry_context=configuration.telemetry.value,
        sources=[SourceView(
            label=source.label, cited=source.cited, document=source.result.passage.document,
            chapter=source.result.passage.chapter, section=source.result.passage.section,
            pages=source.result.passage.pages, text=source.result.passage.text,
            score=round(source.result.score, 2)) for source in answer.sources],
        omitted_passages=answer.omitted_passages,
        notices=[NoticeView(**asdict(notice)) for notice in answer.notices],
        reading_notes=list(answer.reading_notes),
        retrieval_time_s=answer.retrieval_time,
        diagnostics=DiagnosticsView(
            route=answer.route and answer.route.value, search_method=answer.search_method,
            search_problem=answer.search_problem,
            evidence=assessment and assessment.support.value,
            evidence_method=assessment and assessment.method,
            evidence_problem=assessment and assessment.problem,
            evidence_time_s=assessment.time_s if assessment else 0.0),
        inference=InferenceInfo(
            prompt_tokens=generation.prompt_tokens, output_tokens=generation.output_tokens,
            time_to_first_token_s=generation.time_to_first_token,
            total_time_s=generation.total_time),
    )
