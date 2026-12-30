"""Tests that need no model and no llama.cpp files.

    python -m unittest discover -s tests -t .
"""

import json
import socket
import threading
import unittest
from http.server import BaseHTTPRequestHandler, HTTPServer
from pathlib import Path
from tempfile import TemporaryDirectory

from backend.app.llm.client import (
    GenerationSettings, LlamaCppClient, LLMError, Message, PromptTooLongError,
)
from backend.app.llm.server import LlamaServer, ServerError, parse_offloaded_layers
from backend.app.services.models import CHOICES
from experiments.local_inference.common import load_config

GOOD_STREAM = [
    {"choices": [{"delta": {"role": "assistant", "content": None}, "finish_reason": None}]},
    {"choices": [{"delta": {"content": "Desc"}, "finish_reason": None}]},
    {"choices": [{"delta": {"content": "ending."}, "finish_reason": None}]},
    {"choices": [{"delta": {}, "finish_reason": "stop"}]},
    {"choices": [], "usage": {"prompt_tokens": 5, "completion_tokens": 2},
     "timings": {"prompt_per_second": 50.0, "predicted_per_second": 10.0}},
]


class FakeServer(BaseHTTPRequestHandler):
    stream: list = GOOD_STREAM
    token_count = 5
    requests: list = []

    def do_POST(self):
        body = json.loads(self.rfile.read(int(self.headers["Content-Length"])))
        type(self).requests.append((self.path, body))
        if self.path == "/apply-template":
            data = json.dumps({"prompt": "rendered"})
        elif self.path == "/tokenize":
            data = json.dumps({"tokens": [1] * self.token_count})
        else:
            data = "".join(f"data: {json.dumps(event)}\n\n" for event in self.stream)
            data += "data: [DONE]\n\n"
        self.send_response(200)
        self.end_headers()
        self.wfile.write(data.encode())

    def log_message(self, *_):
        pass


class ClientTests(unittest.TestCase):
    def setUp(self):
        FakeServer.stream, FakeServer.token_count, FakeServer.requests = GOOD_STREAM, 5, []
        self.server = HTTPServer(("127.0.0.1", 0), FakeServer)
        threading.Thread(target=self.server.serve_forever, daemon=True).start()
        self.client = LlamaCppClient(
            self.server.server_port, context_size=300,
            template_options={"enable_thinking": False}, timeout=5,
        )
        self.messages = [Message("user", "Climbing or descending?")]

    def tearDown(self):
        self.server.shutdown()
        self.server.server_close()

    def test_collects_streamed_answer_and_counts(self):
        result = self.client.generate(self.messages, GenerationSettings())
        self.assertEqual(result.text, "Descending.")
        self.assertEqual(result.finish_reason, "stop")
        self.assertEqual((result.prompt_tokens, result.output_tokens), (5, 2))
        self.assertIsNotNone(result.time_to_first_token)

    def test_sends_greedy_settings_and_disables_thinking(self):
        self.client.generate(self.messages, GenerationSettings())
        path, body = FakeServer.requests[-1]
        self.assertEqual(path, "/v1/chat/completions")
        self.assertEqual((body["temperature"], body["top_k"]), (0.0, 1))
        self.assertFalse(body["cache_prompt"])
        self.assertEqual(body["chat_template_kwargs"], {"enable_thinking": False})

    def test_long_prompt_is_rejected_before_generation(self):
        FakeServer.token_count = 45
        with self.assertRaises(PromptTooLongError):
            self.client.generate(self.messages, GenerationSettings(max_tokens=256))
        self.assertNotIn("/v1/chat/completions", [path for path, _ in FakeServer.requests])

    def test_prompt_that_fits_exactly_is_accepted(self):
        FakeServer.token_count = 44
        self.client.generate(self.messages, GenerationSettings(max_tokens=256))

    def test_error_during_stream_is_reported(self):
        FakeServer.stream = [{"error": {"message": "out of memory"}}]
        with self.assertRaisesRegex(LLMError, "out of memory"):
            self.client.generate(self.messages, GenerationSettings())

    def test_incomplete_stream_is_an_error(self):
        FakeServer.stream = GOOD_STREAM[:2]
        with self.assertRaises(LLMError):
            self.client.generate(self.messages, GenerationSettings())

    def test_unreachable_server_is_reported(self):
        client = LlamaCppClient(port=1, context_size=300, timeout=2)
        with self.assertRaises(LLMError):
            client.generate(self.messages, GenerationSettings())


class ServerTests(unittest.TestCase):
    def make(self, **options):
        return LlamaServer(Path("llama-server.exe"), Path("model.gguf"), Path("x.log"),
                           **{"backend": "cpu", **options})

    def test_only_listens_locally(self):
        command = self.make().command()
        self.assertEqual(command[command.index("--host") + 1], "127.0.0.1")

    def test_backend_controls_gpu_use(self):
        cpu, gpu = self.make().command(), self.make(backend="vulkan").command()
        self.assertEqual(cpu[cpu.index("--device") + 1], "none")
        self.assertEqual(gpu[gpu.index("--gpu-layers") + 1], "all")
        with self.assertRaises(ValueError):
            self.make(backend="cuda")

    def test_adapter_is_passed_to_the_server(self):
        command = self.make(adapters=[Path("tutor.gguf")]).command()
        self.assertEqual(command[command.index("--lora") + 1], "tutor.gguf")

    def test_name_and_template_options_are_passed_to_the_server(self):
        command = self.make(alias="m", template_options={"enable_thinking": False}).command()
        self.assertEqual(command[command.index("--alias") + 1], "m")
        self.assertEqual(json.loads(command[command.index("--chat-template-kwargs") + 1]),
                         {"enable_thinking": False})

    def test_second_server_on_the_same_port_is_refused(self):
        with socket.create_server(("127.0.0.1", 0)) as other, TemporaryDirectory() as folder:
            file = Path(folder) / "file"
            file.touch()
            server = LlamaServer(file, file, Path(folder) / "log", "cpu",
                                 port=other.getsockname()[1])
            with self.assertRaisesRegex(ServerError, "already in use"):
                server.start()
            self.assertIsNone(server.process)

    def test_missing_files_give_a_clear_error(self):
        with self.assertRaisesRegex(ServerError, "setup_local_inference"):
            self.make().start()

    def test_reads_offloaded_layers_from_log(self):
        self.assertEqual(parse_offloaded_layers("x: offloaded 37/37 layers to GPU\n"), (37, 37))
        self.assertEqual(parse_offloaded_layers("no gpu here"), (0, 0))


class ConfigTests(unittest.TestCase):
    def test_downloads_are_pinned_and_paths_are_relative(self):
        config = load_config()
        for model in config["models"].values():
            self.assertEqual(Path(model["file"]).name, model["file"])
            self.assertRegex(model["sha256"], r"^[0-9a-f]{64}$")
            if "url" in model:
                self.assertRegex(model["url"], r"/resolve/[0-9a-f]{40}/")
            else:
                self.assertIn(model["quantised_from"], config["models"])
        adapter = config["adapters"][CHOICES["E8"].adapter]
        self.assertRegex(adapter["base_url"], r"^https://.+/resolve/[0-9a-f]{40}/$")
        self.assertEqual(set(adapter["files"]), {"adapter.gguf", "run.json"})
        for expected in adapter["files"].values():
            self.assertRegex(expected, r"^[0-9a-f]{64}$")


if __name__ == "__main__":
    unittest.main()
