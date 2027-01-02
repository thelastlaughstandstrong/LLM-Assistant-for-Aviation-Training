"""Interface to a language model, and a client for a local llama.cpp server.

This module does not depend on FastAPI or on any third-party package, so the
application, the benchmarks and the tests can all use it.
"""

from __future__ import annotations

import copy
import http.client
import json
import re
import time
from collections.abc import Iterator
from contextlib import contextmanager
from dataclasses import asdict, dataclass, field
from typing import Any, Protocol


class LLMError(RuntimeError):
    """The model could not produce an answer."""


class PromptTooLongError(LLMError):
    """The prompt and the requested output do not fit in the context window."""

    def __init__(self, prompt_tokens: int, max_tokens: int, context_size: int) -> None:
        super().__init__(
            f"Prompt has {prompt_tokens} tokens. With {max_tokens} output tokens it "
            f"exceeds the {context_size}-token context."
        )
        self.prompt_tokens = prompt_tokens
        self.max_tokens = max_tokens
        self.context_size = context_size


class LLMUnavailableError(LLMError):
    """The inference server cannot be reached or is still loading its model."""


class ModelNotAvailableError(LLMError):
    """The inference server is running, but with a different model."""


class AdapterNotAvailableError(LLMError):
    """The inference server runs the right model, but without the requested adapter."""


class LLMTimeoutError(LLMError):
    """The inference server did not answer in time."""


class LLMResponseError(LLMError):
    """The inference server returned an error or something unreadable."""


@dataclass(frozen=True)
class Message:
    role: str
    content: str


@dataclass(frozen=True)
class GenerationSettings:
    """Sampling settings. The defaults give greedy decoding."""

    max_tokens: int = 256
    temperature: float = 0.0
    top_p: float = 1.0
    top_k: int = 1
    min_p: float = 0.0
    repeat_penalty: float = 1.0
    seed: int = 42
    # Reuse of a previously processed prompt prefix. Off by default so that
    # each request is independent and timings cover the whole prompt.
    cache_prompt: bool = False
    # Keep generating after the model's end token. For speed tests only.
    ignore_eos: bool = False


@dataclass(frozen=True)
class GenerationResult:
    text: str
    reasoning_text: str
    finish_reason: str
    prompt_tokens: int
    output_tokens: int
    # Measured by this client, in seconds.
    time_to_first_token: float | None
    total_time: float
    # Reported by the server: token counts and speeds for each stage.
    server_timings: dict[str, Any] = field(default_factory=dict)


@dataclass(frozen=True)
class ModelStatus:
    model: str
    context_size: int


class LLMClient(Protocol):
    """What the rest of the application may assume about a language model."""

    def status(self) -> ModelStatus:
        """Return the model that is ready to answer, or raise an LLMError."""

    def generate(
        self, messages: list[Message], settings: GenerationSettings,
        schema: dict[str, Any] | None = None, timeout: float | None = None,
    ) -> GenerationResult:
        """With a JSON schema, the text can only be JSON of that form."""

    def loaded_adapters(self) -> list[str]:
        """Names of the adapters that requests can use."""

    def for_adapter(self, name: str | None) -> LLMClient:
        """A client whose requests use this adapter, or None for the base model alone."""


class LlamaCppClient:
    """Client for `llama-server`, using its OpenAI-compatible chat endpoint.

    The server applies the chat template stored in the model file.
    `template_options` are passed to that template, for example
    `{"enable_thinking": False}` for Qwen3.

    If `model` is given, `status` and `generate` fail when the server reports
    another model name, so an answer is never credited to the wrong model.
    `timeout` limits generation, including any wait for the server to become free. A
    server that stalls after the first words can take up to twice as long to fail.
    `status_timeout` limits a status check.
    """

    def __init__(
        self,
        port: int,
        context_size: int,
        template_options: dict[str, Any] | None = None,
        host: str = "127.0.0.1",
        timeout: float = 600.0,
        model: str | None = None,
        status_timeout: float = 3.0,
    ) -> None:
        self.host = host
        self.port = port
        self.context_size = context_size
        self.template_options = dict(template_options or {})
        self.timeout = timeout
        self.model = model
        self.status_timeout = status_timeout
        self.adapter: str | None = None
        self.adapter_chosen = False  # False: the server's own adapter strength applies

    @contextmanager
    def _response(
        self, method: str, path: str, body: Any, timeout: float
    ) -> Iterator[http.client.HTTPResponse]:
        """Open a successful response, and translate every failure to an LLMError."""
        connection = http.client.HTTPConnection(self.host, self.port, timeout=timeout)
        try:
            try:
                connection.connect()
            except OSError as error:  # includes a timeout while connecting
                raise LLMUnavailableError(
                    f"No inference server at {self.host}:{self.port}: {error}"
                ) from error
            payload = None if body is None else json.dumps(body)
            connection.request(method, path, payload, {"Content-Type": "application/json"})
            response = connection.getresponse()
            if response.status == 503:
                raise LLMUnavailableError(
                    f"The inference server is not ready: {_error_text(response.read())}")
            if response.status != 200:
                raise LLMResponseError(
                    f"{path} returned {response.status}: {_error_text(response.read())}")
            yield response
        except TimeoutError as error:
            raise LLMTimeoutError(f"{path} did not finish within {timeout:g} s.") from error
        except (OSError, http.client.HTTPException) as error:
            raise LLMUnavailableError(f"Connection lost during {path}: {error}") from error
        except (ValueError, KeyError, TypeError, AttributeError) as error:
            raise LLMResponseError(
                f"{path} returned an unreadable response: {error!r}") from error
        finally:
            connection.close()

    def _request(
        self, method: str, path: str, body: Any = None, timeout: float | None = None
    ) -> Any:
        with self._response(method, path, body, timeout or self.timeout) as response:
            return json.loads(response.read())

    def _post_for(self, key: str, expected: type, path: str, body: Any) -> Any:
        answer = self._request("POST", path, body)
        if not isinstance(answer, dict) or not isinstance(answer.get(key), expected):
            raise LLMResponseError(f"{path} returned no usable {key!r}.")
        return answer[key]

    def status(self) -> ModelStatus:
        try:
            properties = self._request("GET", "/props", timeout=self.status_timeout)
            status = ModelStatus(
                model=str(properties["model_alias"]),
                context_size=int(properties["default_generation_settings"]["n_ctx"]),
            )
        except (KeyError, TypeError, ValueError) as error:
            raise LLMResponseError(f"/props is missing expected fields: {error!r}") from error
        if self.model is not None and status.model != self.model:
            raise ModelNotAvailableError(
                f"Expected model {self.model!r}, but the inference server runs {status.model!r}."
            )
        return status

    def properties(self) -> dict[str, Any]:
        return self._request("GET", "/props")

    def set_adapter_scale(self, scale: float) -> None:
        """Switch the loaded adapter on (1.0) or off (0.0), and confirm it.

        This changes every request that does not state a strength itself. The evaluation uses
        it, and the start script makes the base model the server's default with it. The API
        never calls it, because overlapping requests would change each other's model.
        """
        self._request("POST", "/lora-adapters", [{"id": 0, "scale": scale}])
        adapters = self._request("GET", "/lora-adapters")
        if [adapter["scale"] for adapter in adapters] != [scale]:
            raise LLMResponseError(f"The adapter scale could not be set to {scale}.")

    def _adapters(self, timeout: float | None = None) -> dict[str, int]:
        """The server's number for each loaded adapter, by the name of its folder."""
        found = self._request("GET", "/lora-adapters", timeout=timeout)
        try:
            return {re.split(r"[\\/]", item["path"])[-2]: item["id"] for item in found}
        except (KeyError, TypeError, IndexError) as error:
            raise LLMResponseError(f"/lora-adapters is unreadable: {error!r}") from error

    def loaded_adapters(self) -> list[str]:
        return list(self._adapters(self.status_timeout))

    def for_adapter(self, name: str | None) -> LlamaCppClient:
        chosen = copy.copy(self)
        chosen.adapter, chosen.adapter_chosen = name, True
        return chosen

    def _adapter_strengths(self) -> dict[str, Any]:
        """The part of a request that says which adapters apply to this request only.

        Every loaded adapter is listed, because the server's default may be another one. The
        server ignores a number it does not know and would answer with the base model, so a
        missing adapter must be found here.
        """
        if not self.adapter_chosen:
            return {}
        loaded = self._adapters()
        if self.adapter is not None and self.adapter not in loaded:
            raise AdapterNotAvailableError(f"The adapter {self.adapter!r} is not loaded.")
        return {"lora": [{"id": number, "scale": float(name == self.adapter)}
                         for name, number in loaded.items()]}

    def render_prompt(self, messages: list[Message]) -> str:
        """Return the exact text that the chat template produces."""
        body = {
            "messages": [asdict(message) for message in messages],
            "chat_template_kwargs": self.template_options,
        }
        return self._post_for("prompt", str, "/apply-template", body)

    def count_prompt_tokens(self, messages: list[Message]) -> int:
        body = {
            "content": self.render_prompt(messages),
            "add_special": True,
            "parse_special": True,
        }
        return len(self._post_for("tokens", list, "/tokenize", body))

    def check_fits(self, messages: list[Message], max_tokens: int) -> int:
        """Raise instead of allowing the prompt to be cut. Return its length."""
        context_size = self.context_size
        if self.model is not None:  # also confirms that the right model is loaded
            context_size = min(context_size, self.status().context_size)
        prompt_tokens = self.count_prompt_tokens(messages)
        if prompt_tokens + max_tokens > context_size:
            raise PromptTooLongError(prompt_tokens, max_tokens, context_size)
        return prompt_tokens

    def generate(
        self, messages: list[Message], settings: GenerationSettings,
        schema: dict[str, Any] | None = None, timeout: float | None = None,
    ) -> GenerationResult:
        timeout = timeout or self.timeout
        self.check_fits(messages, settings.max_tokens)
        body = {
            **asdict(settings),
            "messages": [asdict(message) for message in messages],
            "chat_template_kwargs": self.template_options,
            "stream": True,
            "stream_options": {"include_usage": True},
            **self._adapter_strengths(),
        }
        if schema is not None:
            body["json_schema"] = schema

        text: list[str] = []
        reasoning: list[str] = []
        finish_reason = ""
        usage: dict[str, Any] = {}
        timings: dict[str, Any] = {}
        first_token_at: float | None = None

        started = time.perf_counter()
        with self._response("POST", "/v1/chat/completions", body, timeout) as response:
            for raw_line in response:
                # The socket timeout restarts with every line, so also limit the total.
                if time.perf_counter() - started > timeout:
                    raise TimeoutError
                line = raw_line.decode("utf-8").strip()
                if not line.startswith("data:"):
                    continue
                data = line[len("data:"):].strip()
                if data == "[DONE]":
                    break
                event = json.loads(data)
                if "error" in event:
                    raise LLMResponseError(f"Generation failed: {event['error']}")
                usage = event.get("usage") or usage
                timings = event.get("timings") or timings
                for choice in event.get("choices", []):
                    delta = choice.get("delta", {})
                    if delta.get("content"):
                        if first_token_at is None:
                            first_token_at = time.perf_counter()
                        text.append(delta["content"])
                    if delta.get("reasoning_content"):
                        reasoning.append(delta["reasoning_content"])
                    finish_reason = choice.get("finish_reason") or finish_reason

        if not finish_reason:
            raise LLMResponseError("The response ended before the model finished.")
        return GenerationResult(
            text="".join(text).strip(),
            reasoning_text="".join(reasoning).strip(),
            finish_reason=finish_reason,
            prompt_tokens=usage.get("prompt_tokens", 0),
            output_tokens=usage.get("completion_tokens", 0),
            time_to_first_token=None if first_token_at is None else first_token_at - started,
            total_time=time.perf_counter() - started,
            server_timings=timings,
        )


def _error_text(data: bytes) -> str:
    try:
        return str(json.loads(data)["error"]["message"])
    except (ValueError, KeyError, TypeError):
        return data[:200].decode("utf-8", "replace")
