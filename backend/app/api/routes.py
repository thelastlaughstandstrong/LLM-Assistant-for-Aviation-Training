"""HTTP endpoints.

These are plain functions, not `async`, because the model client blocks while it
waits. FastAPI runs plain functions in worker threads, so /health still answers
while /chat is waiting for the model.
"""

from __future__ import annotations

from typing import Annotated

from fastapi import APIRouter, Depends, Request, Response

from backend.app.api.errors import describe
from backend.app.config import Settings
from backend.app.llm.client import LLMClient, LLMError
from backend.app.schemas.chat import (
    ChatRequest, ChatResponse, ErrorResponse, HealthResponse, InferenceInfo, ModelOption,
)
from backend.app.services.chat import answer_question
from backend.app.services.models import CHOICES, can_choose, is_available, select
from backend.app.services.procedures import check_procedures
from backend.app.services.scope import check_scope

router = APIRouter()


def get_settings(request: Request) -> Settings:
    return request.app.state.settings


def get_client(request: Request) -> LLMClient:
    return request.app.state.client


SettingsParameter = Annotated[Settings, Depends(get_settings)]
ClientParameter = Annotated[LLMClient, Depends(get_client)]


@router.get("/health", responses={503: {"model": HealthResponse,
                                        "description": "The model cannot answer"}})
def health(
    response: Response, settings: SettingsParameter, client: ClientParameter
) -> HealthResponse:
    """Report whether the backend can reach the configured model, and which can be chosen."""
    def options(running: bool) -> list[ModelOption]:
        if not can_choose(settings.model):
            return []
        return [ModelOption(id=key, label=choice.label,
                            available=running and is_available(client, choice))
                for key, choice in CHOICES.items()]

    try:
        status = client.status()
        models = options(running=True)
    except LLMError as error:
        response.status_code = 503
        _, code, message = describe(error)
        return HealthResponse(status="unavailable", model=settings.model,
                              problem=code, message=message, models=options(running=False))
    return HealthResponse(status="ok", model=status.model, context_size=status.context_size,
                          models=models)


@router.post("/chat", responses={
    400: {"model": ErrorResponse, "description": "Unreadable request body"},
    413: {"model": ErrorResponse, "description": "Too long for the model's context"},
    422: {"model": ErrorResponse, "description": "Invalid request or out of scope"},
    500: {"model": ErrorResponse, "description": "Unexpected error"},
    502: {"model": ErrorResponse, "description": "Unusable response from the model"},
    503: {"model": ErrorResponse, "description": "Model not available"},
    504: {"model": ErrorResponse, "description": "The model took too long"},
})
def chat(
    request: ChatRequest, settings: SettingsParameter, client: ClientParameter
) -> ChatResponse:
    """Answer one question. Each request is independent: no conversation is stored."""
    context = request.context
    check_scope(request.question,
                [*filter(None, [context.observations]), *context.passages] if context else [])
    check_procedures(request.question)
    chosen = select(client, settings.model, None)
    result = answer_question(request, chosen.client, settings.generation())
    return ChatResponse(
        answer=result.text,
        model=chosen.model,
        finish_reason=result.finish_reason,
        inference=InferenceInfo(
            prompt_tokens=result.prompt_tokens,
            output_tokens=result.output_tokens,
            time_to_first_token_s=result.time_to_first_token,
            total_time_s=result.total_time,
        ),
    )
