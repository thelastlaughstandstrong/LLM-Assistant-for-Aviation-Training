"""Start AeroTutor in one window: inference server, handbook search, backend and browser.
Used by Start.bat.

    python -m scripts.start_app
    python -m scripts.start_app --backend cpu --base-only

The programs are the ones that can also be started by hand (scripts.run_inference_server,
scripts.run_embedding_server and backend.app), with the same AEROTUTOR_ settings. A program that already runs is used, not
started again, and it is left running at the end. A backend of another folder is never used.
Ctrl+C stops what was started here.
AeroTutor also works without the embedding server: the handbook is then searched by words only.
"""

from __future__ import annotations

import argparse
import http.client
import json
import msvcrt
import signal
import subprocess
import sys
import time
import webbrowser
from contextlib import suppress
from pathlib import Path
from typing import IO, Any

from backend.app.config import INSTALLATION, ROOT, Settings, load_settings
from backend.app.llm.client import LlamaCppClient, LLMError, ModelNotAvailableError
from backend.app.llm.server import LOCAL_ADDRESS, port_in_use
from backend.app.main import FRONTEND_DIR
from backend.app.rag.embeddings import MODEL as EMBEDDING_MODEL
from backend.app.rag.embeddings import Embedder, EmbeddingError
from experiments.local_inference.common import LOG_DIR, executable, load_config, models_dir

START_TIMEOUT = 180.0
EMBEDDING_TIMEOUT = 30.0
WORDS_ONLY = "The handbook will be searched by words only."


class StartError(RuntimeError):
    """AeroTutor cannot start. The message says what to do."""


def missing_files(settings: Settings, backend: str) -> list[str]:
    config = load_config()
    if settings.model not in config["models"]:
        raise StartError(f"AEROTUTOR_MODEL is {settings.model!r}, which Start.bat does not support. "
                         "Remove the setting, or start both programs by hand (docs/SETUP.md).")
    needed = {
        "inference program": executable(config, backend),
        "model": models_dir() / config["models"][settings.model]["file"],
        "web page": FRONTEND_DIR / "index.html",
    }
    return [f"{name}: {path}" for name, path in needed.items() if not path.is_file()]


def health(port: int) -> tuple[int, Any]:
    """Status and JSON of /health. Status 0 means that no usable answer came."""
    connection = http.client.HTTPConnection(LOCAL_ADDRESS, port, timeout=5)
    try:
        connection.request("GET", "/health")
        response = connection.getresponse()
        return response.status, json.loads(response.read())
    except (OSError, http.client.HTTPException, ValueError):
        return 0, None
    finally:
        connection.close()


def occupied(port: int, setting: str) -> StartError:
    return StartError(
        f"Port {port} is used by another program. Close that program, or set {setting} in .env.\n"
        "To find it, run this in PowerShell:\n"
        f"  Get-Process -Id (Get-NetTCPConnection -LocalPort {port} -State Listen).OwningProcess")


def backend_running(port: int) -> bool:
    """Only a backend of this folder is used. Another copy would show its own page and answers."""
    if not port_in_use(port):
        return False
    _, body = health(port)
    if isinstance(body, dict) and {"status", "model", "models"} <= body.keys():
        if body.get("installation") == INSTALLATION:  # older versions do not send it
            return True
        raise StartError(
            f"Another copy of AeroTutor already runs on port {port}: from a different folder, or an "
            "older version.\nIt was not stopped, and it is not used.\n"
            "Close its window and run Start.bat again. To run both, set AEROTUTOR_BACKEND_PORT in "
            ".env, for example to 8010.")
    raise occupied(port, "AEROTUTOR_BACKEND_PORT")


def inference_running(settings: Settings) -> bool:
    port = settings.inference_port
    if not port_in_use(port):
        return False
    deadline = time.monotonic() + START_TIMEOUT
    while health(port)[0] == 503 and time.monotonic() < deadline:  # still loading its model
        time.sleep(1)
    try:
        LlamaCppClient(port, settings.context_size, model=settings.model).status()
    except ModelNotAvailableError as error:
        raise StartError(f"{error}\nStop that server, then try again.") from None
    except LLMError:
        raise occupied(port, "AEROTUTOR_INFERENCE_URL") from None
    return True


class Program:
    """A program started here. Its output goes to a log file."""

    def __init__(self, name: str, log_file: Path, *arguments: str, hint: str = "") -> None:
        self.name, self.log_file, self.hint = name, log_file, hint
        with log_file.open("wb") as log:
            self.process = subprocess.Popen([sys.executable, "-m", *arguments], cwd=ROOT,
                                            stdin=subprocess.DEVNULL, stdout=log, stderr=log)

    def output(self) -> str:
        return self.log_file.read_text("utf-8", "replace")

    def check(self) -> None:
        if self.process.poll() is not None:
            last = "\n".join(self.output().strip().splitlines()[-8:])
            raise StartError(f"The {self.name} stopped. Its last messages:\n\n{last}\n\n"
                             f"Full log: {self.log_file}{self.hint}")

    def stop(self, grace: float) -> None:
        """After Ctrl+C the program stops by itself. Otherwise, end it and what it started."""
        with suppress(subprocess.TimeoutExpired):
            self.process.wait(grace)
        if self.process.poll() is None:
            subprocess.run(["taskkill", "/T", "/F", "/PID", str(self.process.pid)],
                           stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
            self.process.wait()


def single_start(lock: IO[bytes]) -> bool:
    """False if another window is starting or running AeroTutor from this folder."""
    try:
        msvcrt.locking(lock.fileno(), msvcrt.LK_NBLCK, 1)
        return True
    except OSError:
        return False


def start_inference(settings: Settings, options: list[str], programs: list[Program]) -> None:
    print("[1/3] Loading the model. This can take a minute ...", flush=True)
    program = Program("inference server", LOG_DIR / "start-inference.log",
                      "scripts.run_inference_server", *options,
                      hint="\nIf the graphics card or its driver is the problem, try: "
                           "Start.bat --backend cpu")
    programs.append(program)
    # The script itself stops with an error if the model does not load in time.
    while "Ready after" not in program.output():
        program.check()
        time.sleep(0.3)
    e8 = "E3 and E8" if "with E8" in program.output() else "E3 only (E8 is not loaded)"
    print(f"      Ready on port {settings.inference_port}. Models: {e8}", flush=True)


def start_embedding(settings: Settings, programs: list[Program]) -> Program | None:
    """Optional: every problem is only a message."""
    if settings.retrieval_method != "hybrid":
        print("[2/3] Handbook search by meaning is switched off in the settings.", flush=True)
        return None
    port = settings.embedding_port
    if port_in_use(port):
        try:
            Embedder(port).check()
            print(f"[2/3] An embedding server already runs on port {port}. Using it.", flush=True)
        except EmbeddingError:
            print(f"[2/3] Port {port} is used by another program. {WORDS_ONLY} To change the port, "
                  "set AEROTUTOR_EMBEDDING_URL in .env.", flush=True)
        return None
    if not ((models_dir() / EMBEDDING_MODEL["file"]).is_file()
            and executable(load_config(), "cpu").is_file()):
        print(f"[2/3] The model for the handbook search is not installed. {WORDS_ONLY} "
              "Setup.bat installs it.", flush=True)
        return None
    print("[2/3] Starting the handbook search ...", flush=True)
    program = Program("embedding server", LOG_DIR / "start-embedding.log",
                      "scripts.run_embedding_server")
    programs.append(program)  # first, so that Ctrl+C also stops it while it starts
    deadline = time.monotonic() + EMBEDDING_TIMEOUT
    while "Ready" not in program.output():
        if program.process.poll() is not None or time.monotonic() > deadline:
            program.stop(0)
            programs.remove(program)
            print(f"      It did not start. {WORDS_ONLY} See {program.log_file}.", flush=True)
            return None
        time.sleep(0.2)
    print(f"      Ready on port {port}.", flush=True)
    return program


def start_backend(settings: Settings, programs: list[Program]) -> None:
    print("[3/3] Starting the backend ...", flush=True)
    program = Program("backend", LOG_DIR / "start-backend.log", "backend.app")
    programs.append(program)
    deadline = time.monotonic() + START_TIMEOUT
    while not (port_in_use(settings.backend_port) and backend_running(settings.backend_port)):
        program.check()
        if time.monotonic() > deadline:
            raise StartError(f"The backend did not answer in time. See {program.log_file}.")
        time.sleep(0.3)
    print(f"      Ready on port {settings.backend_port}.", flush=True)


def run(settings: Settings, backend: str, options: list[str], browser: bool) -> None:
    url = f"http://{LOCAL_ADDRESS}:{settings.backend_port}"
    LOG_DIR.mkdir(exist_ok=True)
    with (LOG_DIR / "start.lock").open("ab") as lock:
        if not single_start(lock):
            if not backend_running(settings.backend_port):
                print("AeroTutor is already starting in another window, which will open the browser.",
                      flush=True)
                time.sleep(4)  # time to read this before the window closes
                return
            print(f"AeroTutor is already running in another window. Opening {url}")
            if browser:
                webbrowser.open(url)
            return

        # Both ports are checked before anything starts, so a conflict shows at once.
        has_backend, has_inference = backend_running(settings.backend_port), inference_running(settings)
        missing = missing_files(settings, backend)
        if missing and not (has_backend and has_inference):
            raise StartError("Some files are missing. Run Setup.bat first.\n  " + "\n  ".join(missing))

        programs: list[Program] = []
        grace = 0.0
        try:
            if has_inference:
                print(f"[1/3] An inference server already runs on port {settings.inference_port}. Using it.")
            else:
                start_inference(settings, options, programs)
            embedding = start_embedding(settings, programs)
            if has_backend:
                print(f"[3/3] The backend already runs on port {settings.backend_port}. Using it.")
            else:
                start_backend(settings, programs)
            print(f"\nAeroTutor is ready: {url}", flush=True)
            if browser:
                webbrowser.open(url)
            if not programs:
                print("Nothing new was started. Stop AeroTutor in the windows where it was started.")
                return
            print("For education and simulation only. Not for real flight.\n\n"
                  "Keep this window open. To stop AeroTutor, close it, or press Ctrl+C and then Y.", flush=True)
            while True:
                if embedding in programs and embedding.process.poll() is not None:
                    programs.remove(embedding)
                    print(f"The embedding server stopped. {WORDS_ONLY}", flush=True)
                for program in programs:
                    program.check()
                time.sleep(0.5)
        except KeyboardInterrupt:
            grace = 15.0
            print("\nStopping ...", flush=True)
        finally:
            signal.signal(signal.SIGINT, signal.SIG_IGN)  # a second Ctrl+C must not leave programs behind
            for program in reversed(programs):
                program.stop(grace)
        print("AeroTutor has stopped.")


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--backend", choices=["vulkan", "cpu"], default="vulkan",
                        help="cpu is slower, but needs no graphics driver")
    parser.add_argument("--base-only", action="store_true", help="do not load E8")
    parser.add_argument("--no-browser", action="store_true", help="do not open the browser")
    arguments = parser.parse_args()
    options = ["--backend", arguments.backend, *(["--base-only"] if arguments.base_only else [])]
    try:
        run(load_settings(), arguments.backend, options, not arguments.no_browser)
    except StartError as error:
        raise SystemExit(f"\nERROR: {error}") from None
    except KeyboardInterrupt:
        raise SystemExit("Stopped.") from None


if __name__ == "__main__":
    main()
