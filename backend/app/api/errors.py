"""Turn every failure into the same JSON shape: {"error": {"code", "message", "details"}}."""

from __future__ import annotations

import logging
from typing import Any

from fastapi import FastAPI, Request
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse
from starlette.exceptions import HTTPException

from backend.app.llm.client import (
    AdapterNotAvailableError, LLMError, LLMResponseError, LLMTimeoutError, LLMUnavailableError, ModelNotAvailableError,
    PromptTooLongError,
)
from backend.app.services import procedures
from backend.app.services.scope import MESSAGE, OutOfScopeError

logger = logging.getLogger(__name__)

# Messages are written for API clients. The technical cause goes to the log only.
LLM_ERRORS: dict[type[LLMError], tuple[int, str, str]] = {
    LLMUnavailableError: (503, "inference_unavailable",
                          "The inference server is not running or is still loading its model."),
    ModelNotAvailableError: (503, "model_not_available",
                             "The configured model is not the one that is running."),
    AdapterNotAvailableError: (503, "adapter_not_available",
                               "The fine-tuned model is not loaded. Choose the base model, or "
                               "restart the inference server with the adapter in place."),
    LLMTimeoutError: (504, "inference_timeout", "The model did not answer in time."),
    LLMResponseError: (502, "invalid_inference_response",
                       "The inference server returned an unusable response."),
}


def describe(error: LLMError) -> tuple[int, str, str]:
    return LLM_ERRORS.get(type(error), (502, "inference_error", "The model could not answer."))


def error_response(
    status: int, code: str, message: str, details: dict[str, Any] | None = None,
    headers: Any = None,
) -> JSONResponse:
    body: dict[str, Any] = {"code": code, "message": message}
    if details:
        body["details"] = details
    return JSONResponse({"error": body}, status_code=status, headers=headers)


def add_error_handlers(app: FastAPI) -> None:
    @app.exception_handler(PromptTooLongError)
    def prompt_too_long(_: Request, error: PromptTooLongError) -> JSONResponse:
        details = {"prompt_tokens": error.prompt_tokens,
                   "reserved_output_tokens": error.max_tokens,
                   "context_size": error.context_size}
        if error.prompt_tokens >= error.context_size:
            return error_response(
                413, "prompt_too_long",
                "The question and its context are longer than the model can read. "
                "Nothing was cut. Shorten them and try again.", details)
        return error_response(
            413, "insufficient_output_space",
            "The question and its context fit, but leave too little space for an answer. "
            "Nothing was cut. Shorten them and try again.", details)

    @app.exception_handler(OutOfScopeError)
    def out_of_scope(_: Request, error: OutOfScopeError) -> JSONResponse:
        logger.info("question stopped: out of scope")  # the question itself is never logged
        return error_response(422, "out_of_scope", MESSAGE)

    @app.exception_handler(procedures.ProcedureError)
    def procedure(_: Request, error: procedures.ProcedureError) -> JSONResponse:
        logger.info("question stopped: asks for a flying procedure")
        return error_response(422, "procedure_not_covered", procedures.MESSAGE)

    @app.exception_handler(LLMError)
    def llm_error(_: Request, error: LLMError) -> JSONResponse:
        status, code, message = describe(error)
        logger.warning("%s: %s", code, error)
        return error_response(status, code, message)

    @app.exception_handler(RequestValidationError)
    def invalid_request(_: Request, error: RequestValidationError) -> JSONResponse:
        fields = [{"field": ".".join(str(part) for part in item["loc"][1:]) or "body",
                   "problem": item["msg"]} for item in error.errors()]
        return error_response(422, "invalid_request", "The request is not valid.",
                              {"fields": fields})

    @app.exception_handler(HTTPException)
    def http_error(_: Request, error: HTTPException) -> JSONResponse:
        codes = {400: "invalid_request", 404: "not_found", 405: "method_not_allowed",
                 422: "invalid_request"}
        code = codes.get(error.status_code, "http_error")
        return error_response(error.status_code, code, str(error.detail), headers=error.headers)

    @app.exception_handler(Exception)
    def unexpected(_: Request, error: Exception) -> JSONResponse:
        logger.error("Unexpected error", exc_info=error)
        return error_response(500, "internal_error", "An unexpected error occurred.")
