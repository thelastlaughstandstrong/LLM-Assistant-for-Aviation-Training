"""Tests of the launcher and of repeated setup. They need no model and start no real program."""

import hashlib
import io
import json
import threading
import unittest
import zipfile
from contextlib import redirect_stdout
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import patch

from backend.app.config import INSTALLATION
from backend.app.llm.server import free_port
from scripts import setup_local_inference as setup
from scripts import start_app
from tests.test_api import make_settings

AEROTUTOR = {"status": "unavailable", "model": "qwen3-4b-q4", "models": [],
             "installation": INSTALLATION}


class LocalServer:
    """Answers each path with the given JSON, and everything else with 404."""

    def __init__(self, answers):
        class Handler(BaseHTTPRequestHandler):
            def do_GET(self):
                data = json.dumps(answers.get(self.path)).encode()
                self.send_response(200 if self.path in answers else 404)
                self.send_header("Content-Length", str(len(data)))
                self.end_headers()
                self.wfile.write(data)

            def log_message(self, *_):
                pass

        self.server = ThreadingHTTPServer(("127.0.0.1", 0), Handler)
        self.port = self.server.server_port

    def __enter__(self):
        threading.Thread(target=self.server.serve_forever, daemon=True).start()
        return self

    def __exit__(self, *_):
        self.server.shutdown()
        self.server.server_close()


def settings_for(port):
    return make_settings(inference_url=f"http://127.0.0.1:{port}")


class PortTests(unittest.TestCase):
    def test_free_ports_mean_that_nothing_runs(self):
        port = free_port()
        self.assertFalse(start_app.backend_running(port))
        self.assertFalse(start_app.inference_running(settings_for(port)))

    def test_running_backend_is_recognised_even_without_a_model(self):
        with LocalServer({"/health": AEROTUTOR}) as server:
            self.assertTrue(start_app.backend_running(server.port))

    def test_backend_of_another_folder_is_never_used(self):
        older = {key: value for key, value in AEROTUTOR.items() if key != "installation"}
        for body in (older, {**AEROTUTOR, "installation": "0" * 12}):
            with self.subTest(body), LocalServer({"/health": body}) as server:
                with self.assertRaisesRegex(start_app.StartError, "Another copy of AeroTutor"):
                    start_app.backend_running(server.port)

    def test_another_program_on_the_backend_port_is_an_error(self):
        for answers in ({}, {"/health": {"status": "ok"}}, {"/health": ["status"]}):
            with self.subTest(answers), LocalServer(answers) as server:
                with self.assertRaisesRegex(start_app.StartError, "AEROTUTOR_BACKEND_PORT"):
                    start_app.backend_running(server.port)

    def test_inference_server_is_used_only_with_the_configured_model(self):
        for model, usable in (("qwen3-4b-q4", True), ("other", False)):
            properties = {"model_alias": model, "default_generation_settings": {"n_ctx": 4096}}
            with self.subTest(model), LocalServer({"/health": {}, "/props": properties}) as server:
                settings = settings_for(server.port)
                if usable:
                    self.assertTrue(start_app.inference_running(settings))
                else:
                    with self.assertRaisesRegex(start_app.StartError, "runs 'other'"):
                        start_app.inference_running(settings)

    def test_another_program_on_the_inference_port_is_an_error(self):
        with LocalServer({}) as server:
            with self.assertRaisesRegex(start_app.StartError, "AEROTUTOR_INFERENCE_URL"):
                start_app.inference_running(settings_for(server.port))


class FileTests(unittest.TestCase):
    def test_every_missing_file_is_named(self):
        with TemporaryDirectory() as folder, patch.dict("os.environ", {
            "AEROTUTOR_MODELS_DIR": folder, "AEROTUTOR_RUNTIME_DIR": folder,
        }), patch.object(start_app, "FRONTEND_DIR", Path(folder)):
            missing = start_app.missing_files(make_settings(), "vulkan")
        self.assertEqual([line.split(":")[0] for line in missing],
                         ["inference program", "model", "web page"])

    def test_unknown_model_is_explained(self):
        with self.assertRaisesRegex(start_app.StartError, "AEROTUTOR_MODEL"):
            start_app.missing_files(make_settings(model="unknown"), "vulkan")

    def test_second_start_is_noticed(self):
        with TemporaryDirectory() as folder:
            path = Path(folder) / "lock"
            with path.open("ab") as first, path.open("ab") as second:
                self.assertTrue(start_app.single_start(first))
                self.assertFalse(start_app.single_start(second))


class SetupTests(unittest.TestCase):
    def fetched(self, *existing):
        """Names of the files that setup asks for, if these model files exist already."""
        with TemporaryDirectory() as folder, patch.dict("os.environ", {
            "AEROTUTOR_MODELS_DIR": folder, "AEROTUTOR_RUNTIME_DIR": folder,
        }), patch.object(setup, "fetch") as fetch, patch.object(setup, "extract"), \
                patch.object(setup, "quantise"), \
                patch("sys.argv", ["setup", "--models", "qwen3-4b-q4"]):
            for name in existing:
                (Path(folder) / name).touch()
            setup.main()
            return [call.args[1].name for call in fetch.call_args_list]

    def test_large_source_is_downloaded_only_until_the_model_is_made(self):
        self.assertIn("Qwen3-4B-Q8_0.gguf", self.fetched())
        self.assertNotIn("Qwen3-4B-Q8_0.gguf", self.fetched("Qwen3-4B-Q4_K_M-local.gguf"))

    def test_failed_download_is_explained_and_leaves_nothing_behind(self):
        with TemporaryDirectory() as folder, redirect_stdout(io.StringIO()):
            with self.assertRaisesRegex(SystemExit, "internet connection"):
                setup.fetch(f"http://127.0.0.1:{free_port()}/x", Path(folder) / "x", "0" * 64)
            self.assertEqual(list(Path(folder).iterdir()), [])

    def test_e8_is_kept_if_correct_and_never_replaced_if_not(self):
        content = b"adapter"
        name = setup.CHOICES["E8"].adapter
        config = {"adapters": {name: {"base_url": f"http://127.0.0.1:{free_port()}/", "files": {
            "adapter.gguf": hashlib.sha256(content).hexdigest()}}}}
        with TemporaryDirectory() as folder, redirect_stdout(io.StringIO()), \
                patch.dict("os.environ", {"AEROTUTOR_ADAPTERS_DIR": folder}):
            with self.assertRaisesRegex(SystemExit, "download failed"):
                setup.fetch_e8(config)
            file = Path(folder) / name / "adapter.gguf"
            file.write_bytes(content)
            setup.fetch_e8(config)  # nothing answers on that port, so this did not download
            file.write_bytes(b"other")
            with self.assertRaisesRegex(SystemExit, "hash is wrong"):
                setup.fetch_e8(config)
            self.assertEqual(file.read_bytes(), b"other")

    def test_interrupted_extraction_is_repeated(self):
        with TemporaryDirectory() as folder:
            archive, target = Path(folder) / "a.zip", Path(folder) / "program"
            with zipfile.ZipFile(archive, "w") as bundle:
                bundle.writestr("llama-server.exe", "new")
            (Path(folder) / "program.part").mkdir()
            (Path(folder) / "program.part/old").touch()
            setup.extract(archive, target)
            self.assertEqual([file.name for file in target.iterdir()], ["llama-server.exe"])


if __name__ == "__main__":
    unittest.main()
