"""Tests for the API. They need requirements-dev.txt, but no model or GPU."""

import contextlib
import json
import os
import threading
import time
import unittest
from concurrent.futures import ThreadPoolExecutor
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from unittest import mock

from fastapi.testclient import TestClient
from pydantic import ValidationError

from backend.app import __main__ as entry_point
from backend.app.config import ROOT, Settings
from backend.app.llm.client import (
    GenerationResult, LLMResponseError, LLMTimeoutError, LLMUnavailableError,
    ModelNotAvailableError, ModelStatus, PromptTooLongError,
)
from backend.app.main import create_app
from backend.app.services.models import CHOICES
from scripts import run_inference_server

E8 = "e8-main-20261228-1236"


def make_settings(**values):
    """Settings that ignore the developer's own .env file and environment. Most tests expect one
    request to the model for each question, so the evidence check is off unless a test sets it."""
    values.setdefault("evidence_check", "off")
    with mock.patch.dict(os.environ, clear=True):
        return Settings(_env_file=None, **values)


class FakeClient:
    def __init__(self, error=None, text="Descending."):
        self.error, self.text, self.calls, self.adapters = error, text, [], []

    def status(self):
        if self.error:
            raise self.error
        return ModelStatus("qwen3-4b-q4", 4096)

    def loaded_adapters(self):
        return ["e8-main-20261228-1236"]

    def for_adapter(self, name):
        self.adapters.append(name)
        return self

    def generate(self, messages, settings):
        self.calls.append((messages, settings))
        if self.error:
            raise self.error
        return GenerationResult(self.text, "", "stop", 50, 3, 0.1, 0.2)


def make_api(client, **settings):
    # Return 500 responses as a real server would, instead of raising in the test.
    return TestClient(create_app(make_settings(**settings), client), raise_server_exceptions=False)


class ApiTestCase(unittest.TestCase):
    def assert_error(self, response, status, code):
        self.assertEqual(response.status_code, status, response.text)
        body = response.json()
        self.assertEqual(set(body), {"error"})
        self.assertLessEqual(set(body["error"]), {"code", "message", "details"})
        self.assertEqual(body["error"]["code"], code)
        self.assertTrue(body["error"]["message"])
        return body["error"]


class EndpointTests(ApiTestCase):
    def test_healthy(self):
        response = make_api(FakeClient()).get("/health")
        self.assertEqual(response.status_code, 200)
        self.assertEqual((response.json()["status"], response.json()["context_size"]), ("ok", 4096))

    def test_unhealthy_without_a_model(self):
        response = make_api(FakeClient(LLMUnavailableError("C:/secret"))).get("/health")
        self.assertEqual(response.status_code, 503)
        self.assertEqual(response.json()["problem"], "inference_unavailable")
        self.assertNotIn("secret", response.text)

    def test_starts_without_a_model(self):
        with make_api(FakeClient(LLMUnavailableError("down"))) as api:  # runs startup code
            self.assertEqual(api.get("/health").status_code, 503)

    def test_chat(self):
        client = FakeClient()
        response = make_api(client).post("/chat", json={"question": "  Climbing?  "})
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.json(), {
            "answer": "Descending.", "model": "qwen3-4b-q4", "finish_reason": "stop",
            "inference": {"prompt_tokens": 50, "output_tokens": 3,
                          "time_to_first_token_s": 0.1, "total_time_s": 0.2}})
        self.assertTrue(client.calls[0][0][1].content.endswith("Question: Climbing?"))

    def test_context_reaches_the_model_unchanged(self):
        client = FakeClient()
        make_api(client).post("/chat", json={"question": "Why?", "context": {
            "observations": "Altitude: 3200 ft", "passages": ["The needle lags."]}})
        system, user = client.calls[0][0]
        self.assertIn("Altitude: 3200 ft", user.content)
        self.assertIn("[P1] The needle lags.", user.content)
        self.assertIn("The only labels you may cite are: [P1].", system.content)

    def test_invalid_requests(self):
        api = make_api(FakeClient())
        for body in ({}, {"question": ""}, {"question": " \n "}, {"question": 5},
                     {"question": "x" * 4001}, {"question": "Hi", "model": "other"},
                     {"question": "Hi", "context": {"server_url": "http://x"}},
                     {"question": "Hi", "context": {"passages": [""]}}, []):
            with self.subTest(str(body)[:60]):
                error = self.assert_error(api.post("/chat", json=body), 422, "invalid_request")
                self.assertTrue(error["details"]["fields"][0]["field"])
        self.assert_error(api.post("/chat", content=b"{not json",
                                   headers={"Content-Type": "application/json"}),
                          422, "invalid_request")
        self.assert_error(api.post("/chat", content='{"question": "15\u00b0"}'.encode("latin-1"),
                                   headers={"Content-Type": "application/json"}),
                          400, "invalid_request")

    def test_context_overflow(self):
        for tokens, code in ((5000, "prompt_too_long"), (4000, "insufficient_output_space")):
            api = make_api(FakeClient(PromptTooLongError(tokens, 256, 4096)))
            error = self.assert_error(api.post("/chat", json={"question": "Hi"}), 413, code)
            self.assertEqual(error["details"], {
                "prompt_tokens": tokens, "reserved_output_tokens": 256, "context_size": 4096})

    def test_every_failure_has_the_same_shape_and_hides_the_cause(self):
        failures = [
            (LLMUnavailableError("C:/secret"), 503, "inference_unavailable"),
            (ModelNotAvailableError("C:/secret"), 503, "model_not_available"),
            (LLMTimeoutError("C:/secret"), 504, "inference_timeout"),
            (LLMResponseError("C:/secret"), 502, "invalid_inference_response"),
            (ZeroDivisionError("C:/secret"), 500, "internal_error"),
        ]
        for failure, status, code in failures:
            with self.subTest(code), self.assertLogs("backend.app", "WARNING"):
                response = make_api(FakeClient(failure)).post("/chat", json={"question": "Hi"})
                self.assert_error(response, status, code)
                self.assertNotIn("secret", response.text)
        api = make_api(FakeClient())
        self.assert_error(api.get("/missing"), 404, "not_found")
        self.assert_error(api.get("/chat"), 405, "method_not_allowed")

    def test_empty_answer_is_an_error(self):
        with self.assertLogs("backend.app", "WARNING"):
            response = make_api(FakeClient(text="")).post("/chat", json={"question": "Hi"})
        self.assert_error(response, 502, "invalid_inference_response")

    def test_question_is_not_logged(self):
        with self.assertLogs("backend.app", "INFO") as logs:
            make_api(FakeClient()).post("/chat", json={"question": "private words"})
        self.assertNotIn("private words", "".join(logs.output))


class FakeInferenceServer(BaseHTTPRequestHandler):
    """Behaves like llama-server, or misbehaves as a test requests."""

    model, token_count, delay, answer, status = "qwen3-4b-q4", 20, 0.0, None, 200
    tokens = None  # replaces the whole token count response
    adapters = (E8,)  # folders of the loaded adapters
    requests = None  # collects the bodies of generation requests

    def reply(self, data, status=200):
        self.send_response(status)
        self.end_headers()
        with contextlib.suppress(OSError):  # the client may have given up
            self.wfile.write(data if isinstance(data, bytes) else json.dumps(data).encode())

    def do_GET(self):
        if self.status != 200:
            return self.reply({"error": {"message": "Loading model"}}, self.status)
        if self.path == "/lora-adapters":
            return self.reply([{"id": n, "path": f"C:\\adapters\\{name}\\adapter.gguf", "scale": 1.0}
                               for n, name in enumerate(self.adapters)])
        self.reply({"model_alias": self.model, "default_generation_settings": {"n_ctx": 4096}})

    def do_POST(self):
        body = json.loads(self.rfile.read(int(self.headers["Content-Length"])))
        if self.path == "/apply-template":
            return self.reply({"prompt": "rendered"})
        if self.path == "/tokenize":
            return self.reply(self.tokens or {"tokens": [1] * self.token_count})
        if self.requests is not None:
            self.requests.append(body)
        time.sleep(self.delay)
        # Says which adapter was applied, as only the request itself can decide that.
        applied = [self.adapters[item["id"]] for item in body.get("lora", []) if item["scale"]]
        events = [{"choices": [{"delta": {"content": f"Level.{''.join(applied)}"}, "finish_reason": "stop"}]}]
        self.reply(self.answer if self.answer is not None else
                   b"".join(b"data: " + json.dumps(e).encode() + b"\n\n" for e in events))

    def log_message(self, *_):
        pass


class WholePathTests(ApiTestCase):
    """HTTP request to the API, real client, and a fake inference server."""

    def api(self, settings=None, **behaviour):
        handler = type("Handler", (FakeInferenceServer,), behaviour)
        server = ThreadingHTTPServer(("127.0.0.1", 0), handler)
        threading.Thread(target=server.serve_forever, kwargs={"poll_interval": 0.02},
                         daemon=True).start()
        self.addCleanup(server.server_close)
        self.addCleanup(server.shutdown)
        return make_api(None, inference_url=f"http://127.0.0.1:{server.server_port}",
                        **(settings or {}))

    def ask(self, api):
        return api.post("/chat", json={"question": "Climbing?"})

    def test_success(self):
        api = self.api()
        self.assertEqual(api.get("/health").status_code, 200)
        self.assertEqual(self.ask(api).json()["answer"], "Level.")

    def test_context_limit_counts_the_formatted_prompt_and_reserved_output(self):
        self.assertEqual(self.ask(self.api(token_count=4096 - 256)).status_code, 200)
        self.assert_error(self.ask(self.api(token_count=4096 - 255)), 413,
                          "insufficient_output_space")
        self.assert_error(self.ask(self.api(token_count=4096)), 413, "prompt_too_long")

    def test_smaller_running_context_wins_over_the_setting(self):
        api = self.api({"context_size": 8192}, token_count=4096)
        self.assert_error(self.ask(api), 413, "prompt_too_long")

    def test_timeout(self):
        api = self.api({"timeout_seconds": 0.2}, delay=0.6)
        self.assert_error(self.ask(api), 504, "inference_timeout")

    def test_health_answers_while_a_chat_is_waiting(self):
        with self.api(delay=1.0) as api, ThreadPoolExecutor(1) as pool:
            started = time.perf_counter()
            waiting = pool.submit(self.ask, api)
            time.sleep(0.2)
            self.assertEqual(api.get("/health").status_code, 200)
            self.assertLess(time.perf_counter() - started, 0.9)
            self.assertFalse(waiting.done())
            self.assertEqual(waiting.result().status_code, 200)

    def test_malformed_answers(self):
        for answer in (b"data: {broken\n\n", b"data: [1]\n\n", b"not a stream", b"",
                       b"data: \xff\xfe\n\n", b'data: {"error": {"message": "x"}}\n\n'):
            with self.subTest(answer):
                self.assert_error(self.ask(self.api(answer=answer)), 502,
                                  "invalid_inference_response")

    def test_malformed_token_count(self):
        for tokens in ({"wrong": 1}, {"tokens": None}, [1], b"<html>"):
            with self.subTest(tokens):
                self.assert_error(self.ask(self.api(tokens=tokens)), 502,
                                  "invalid_inference_response")

    def test_other_model_is_never_used(self):
        api = self.api(model="qwen3-1.7b-q8")
        self.assertEqual(api.get("/health").json()["problem"], "model_not_available")
        self.assert_error(self.ask(api), 503, "model_not_available")

    def test_model_can_be_changed_by_configuration(self):
        api = self.api({"model": "qwen3-1.7b-q8"}, model="qwen3-1.7b-q8")
        self.assertEqual(self.ask(api).json()["model"], "qwen3-1.7b-q8")

    def ask_about_replay(self, api, **changes):
        return api.post("/ask", json={"scenario_id": "climb-level-off", "position": 70,
                                      "question": "Am I climbing?", **changes})

    def test_chosen_model_answers_and_is_named(self):
        requests = []
        api = self.api(requests=requests)
        for changes, answer, model, label in (
                ({}, "Level.", "qwen3-4b-q4", "E3, base model"),
                ({"model": "E8"}, f"Level.{E8}", f"qwen3-4b-q4+{E8}", "E8, aviation fine-tuned"),
                ({"model": "E3"}, "Level.", "qwen3-4b-q4", "E3, base model")):
            body = self.ask_about_replay(api, **changes).json()
            self.assertEqual((body["answer"], body["model"], body["model_label"]),
                             (answer, model, label))
        self.assertEqual([r["lora"] for r in requests],
                         [[{"id": 0, "scale": scale}] for scale in (0.0, 1.0, 0.0)])
        for request in requests:  # the same question, evidence and settings for both
            del request["lora"]
        self.assertEqual(requests[0], requests[1])
        self.assertEqual(self.ask(api).json()["model"], "qwen3-4b-q4")  # /chat has no choice
        self.assertEqual(requests[-1]["lora"], [{"id": 0, "scale": 0.0}])

    def test_overlapping_questions_keep_their_own_model(self):
        with self.api(delay=0.1) as api, ThreadPoolExecutor(8) as pool:
            asked = ["E3", "E8"] * 8
            answers = [r.json() for r in pool.map(
                lambda model: self.ask_about_replay(api, model=model), asked)]
        for model, body in zip(asked, answers):
            self.assertEqual(E8 in body["answer"], model == "E8")
            self.assertEqual(E8 in body["model"], model == "E8")

    def test_missing_adapter_is_an_error_and_the_base_model_still_answers(self):
        for loaded in ((), ("main-20261228-0437",)):
            requests = []
            api = self.api(adapters=loaded, requests=requests)
            self.assertEqual([(m["id"], m["available"]) for m in api.get("/health").json()["models"]],
                             [("E3", True), ("E8", False)])
            with self.assertLogs("backend.app", "WARNING"):
                self.assert_error(self.ask_about_replay(api, model="E8"), 503, "adapter_not_available")
            self.assertEqual(requests, [])  # llama.cpp would answer with the base model
            self.assertEqual(self.ask_about_replay(api).json()["answer"], "Level.")

    def test_fixed_model_cannot_be_changed(self):
        name, requests = "qwen3-4b-q4+main-20261228-0437", []
        api = self.api({"model": name}, model=name, adapters=("main-20261228-0437",),
                       requests=requests)
        self.assertEqual(api.get("/health").json()["models"], [])
        self.assertEqual(self.ask_about_replay(api).json()["model"], name)
        self.assertNotIn("lora", requests[0])  # the server was started with E7 applied
        for model in ("E3", "E8"):
            self.assert_error(self.ask_about_replay(api, model=model), 503, "model_not_available")
        self.assertEqual(len(requests), 1)

    def test_only_listed_models_are_accepted(self):
        api = self.api()
        self.assertEqual([m["id"] for m in api.get("/health").json()["models"]], ["E3", "E8"])
        for changes in ({"model": "E7"}, {"model": E8}, {"model": "../adapters"}, {"model": ""},
                        {"lora": [{"id": 0, "scale": 1}]}, {"adapter": E8}, {"temperature": 1}):
            self.assert_error(self.ask_about_replay(api, **changes), 422, "invalid_request")

    def test_loading_model(self):
        self.assert_error(self.ask(self.api(status=503)), 503, "inference_unavailable")

    def test_no_server(self):
        api = make_api(None, inference_url="http://127.0.0.1:1")
        self.assert_error(self.ask(api), 503, "inference_unavailable")


class StartScriptTests(unittest.TestCase):
    def start(self, *arguments, **found):
        """Run the script with a server that ends at once. Returns its options and the client."""
        with mock.patch("sys.argv", ["serve", *arguments]), \
                mock.patch.object(run_inference_server, "load_settings", make_settings), \
                mock.patch.object(run_inference_server, "find_adapter", **found) as find, \
                mock.patch.object(run_inference_server, "LlamaServer") as server, \
                mock.patch.object(run_inference_server, "LlamaCppClient") as client, \
                mock.patch("builtins.print") as printed, self.assertRaises(SystemExit):
            server.return_value.load_time, server.return_value.port = 1.0, 8081
            run_inference_server.main()
        return server.call_args.kwargs, client.return_value, find, str(printed.call_args_list)

    def test_e8_is_loaded_but_switched_off(self):
        options, client, find, _ = self.start(return_value="file")
        self.assertEqual((options["alias"], options["adapters"]), ("qwen3-4b-q4", ["file"]))
        self.assertEqual(find.call_args.args[1], E8)
        client.set_adapter_scale.assert_called_once_with(0.0)

    def test_base_model_starts_without_the_adapter(self):
        options, client, _, printed = self.start(
            side_effect=run_inference_server.AdapterError("not found"))
        self.assertEqual((options["alias"], options["adapters"]), ("qwen3-4b-q4", []))
        self.assertIn("E8) is not available: not found", printed)
        client.set_adapter_scale.assert_not_called()

    def test_base_only_does_not_look_for_the_adapter(self):
        options, _, find, _ = self.start("--base-only")
        self.assertEqual(options["adapters"], [])
        find.assert_not_called()

    def test_e7_can_still_be_served_alone(self):
        options, client, _, _ = self.start("--adapter", "main-20261228-0437", return_value="file")
        self.assertEqual(options["alias"], "qwen3-4b-q4+main-20261228-0437")
        client.set_adapter_scale.assert_not_called()

    def test_e8_goes_where_the_setup_guide_puts_it(self):
        setup = (ROOT / "docs/SETUP.md").read_text("utf-8")
        self.assertIn(f"--local-dir adapters/{CHOICES['E8'].adapter}\n", setup)


class SettingsTests(unittest.TestCase):
    def test_defaults_are_local(self):
        settings = make_settings()
        self.assertEqual(settings.backend_host, "127.0.0.1")
        self.assertEqual((settings.inference_host, settings.inference_port), ("127.0.0.1", 8081))

    def test_environment_is_used(self):
        values = {"AEROTUTOR_MODEL": "other", "AEROTUTOR_MAX_OUTPUT_TOKENS": "99",
                  "AEROTUTOR_TEMPERATURE": "0.5"}
        with mock.patch.dict(os.environ, values, clear=True):
            settings = Settings(_env_file=None)
        self.assertEqual(settings.model, "other")
        self.assertEqual((settings.generation().max_tokens, settings.generation().temperature),
                         (99, 0.5))

    def test_unsafe_or_impossible_values_are_rejected(self):
        for values in ({"inference_url": "http://example.com:80"},
                       {"inference_url": "https://127.0.0.1:8081"},
                       {"inference_url": "http://127.0.0.1:8081/path"},
                       {"inference_url": "http://127.0.0.1"}, {"inference_url": "nonsense"},
                       {"max_output_tokens": 4096}, {"timeout_seconds": 0}):
            with self.subTest(values), self.assertRaises(ValidationError):
                make_settings(**values)

    def test_invalid_setting_is_named_at_startup(self):
        for name, value in (("AEROTUTOR_BACKEND_PORT", "abc"),
                            ("AEROTUTOR_CONTEXT_SIZE", "600.5")):
            with mock.patch.dict(os.environ, {name: value}), \
                    self.assertRaisesRegex(SystemExit, name):
                entry_point.main()


if __name__ == "__main__":
    unittest.main()
