"""Answer one trainee question."""

from __future__ import annotations

import logging

from backend.app.llm.client import (
    GenerationResult, GenerationSettings, LLMClient, LLMResponseError,
)
from backend.app.prompts.tutor import build_messages
from backend.app.schemas.chat import ChatRequest

logger = logging.getLogger(__name__)


def answer_question(
    request: ChatRequest, client: LLMClient, settings: GenerationSettings
) -> GenerationResult:
    observations = request.context.observations if request.context else None
    passages = request.context.passages if request.context else []
    result = client.generate(build_messages(request.question, observations, passages), settings)
    if not result.text:
        raise LLMResponseError("The model returned an empty answer.")
    # Sizes and times only: the trainee's text is not logged.
    logger.info(
        "chat finished: reason=%s prompt_tokens=%d output_tokens=%d total=%.2fs",
        result.finish_reason, result.prompt_tokens, result.output_tokens, result.total_time,
    )
    return result
