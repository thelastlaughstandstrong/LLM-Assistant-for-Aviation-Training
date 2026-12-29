"""Start and stop a local llama.cpp server.

The server only ever listens on the local machine: the address is fixed here
and is not configurable.
"""

from __future__ import annotations

import http.client
import json
import re
import socket
import subprocess
import time
from pathlib import Path
from typing import Any

LOCAL_ADDRESS = "127.0.0.1"


class ServerError(RuntimeError):
    """The server did not start correctly."""


def free_port() -> int:
    with socket.socket() as probe:
        probe.bind((LOCAL_ADDRESS, 0))
        return probe.getsockname()[1]


def port_in_use(port: int) -> bool:
    with socket.socket() as probe:
        probe.settimeout(1)
        return probe.connect_ex((LOCAL_ADDRESS, port)) == 0


class LlamaServer:
    """A `llama-server` process, used as a context manager.

    `backend` is "cpu" or "vulkan". With "vulkan", all layers must be on the
    GPU: starting fails if the server log does not confirm it, so a run cannot
    silently fall back to the CPU.
    """

    def __init__(
        self,
        executable: Path,
        model: Path,
        log_file: Path,
        backend: str,
        context_size: int = 4096,
        threads: int | None = None,
        warmup: bool = True,
        adapters: list[Path] | None = None,
        start_timeout: float = 180.0,
        port: int | None = None,
        alias: str | None = None,
        template_options: dict[str, Any] | None = None,
    ) -> None:
        if backend not in ("cpu", "vulkan"):
            raise ValueError(f"Unknown backend: {backend}")
        self.executable = Path(executable)
        self.model = Path(model)
        self.log_file = Path(log_file)
        self.backend = backend
        self.context_size = context_size
        self.threads = threads
        self.warmup = warmup
        self.adapters = [Path(path) for path in adapters or []]
        self.start_timeout = start_timeout
        self.fixed_port = port
        self.alias = alias  # the model name that the server reports
        self.template_options = dict(template_options or {})
        self.port = port or 0
        self.load_time: float | None = None
        self.process: subprocess.Popen | None = None

    def command(self) -> list[str]:
        command = [
            str(self.executable),
            "--model", str(self.model),
            "--host", LOCAL_ADDRESS,
            "--port", str(self.port),
            "--ctx-size", str(self.context_size),
            "--parallel", "1",
            "--fit", "off",          # never reduce settings to fit memory
            "--no-context-shift",    # never drop old tokens
            "--cache-ram", "0",
            "--jinja",
            "--reasoning", "off",
            "--offline",
            "--log-file", str(self.log_file),
            "--log-verbosity", "4",
        ]
        if self.backend == "vulkan":
            command += ["--device", "Vulkan0", "--gpu-layers", "all"]
        else:
            command += ["--device", "none", "--gpu-layers", "0"]
        if self.threads:
            command += ["--threads", str(self.threads)]
        if not self.warmup:
            command += ["--no-warmup"]
        if self.adapters:
            command += ["--lora", ",".join(str(path) for path in self.adapters)]
        if self.alias:
            command += ["--alias", self.alias]
        if self.template_options:
            command += ["--chat-template-kwargs", json.dumps(self.template_options)]
        return command

    def start(self) -> None:
        for path in (self.executable, self.model, *self.adapters):
            if not path.is_file():
                raise ServerError(
                    f"{path.name} not found. Run scripts/setup_local_inference.py first."
                )
        if self.fixed_port and port_in_use(self.fixed_port):
            raise ServerError(
                f"Port {self.fixed_port} is already in use. An inference server may already "
                "be running. Stop it first, or choose another port."
            )
        self.log_file.parent.mkdir(parents=True, exist_ok=True)
        self.log_file.unlink(missing_ok=True)
        self.port = self.fixed_port or free_port()
        started = time.perf_counter()
        self.process = subprocess.Popen(
            self.command(), stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL
        )
        try:
            while not self._is_healthy():
                if self.process.poll() is not None:
                    raise ServerError(
                        f"Server exited with code {self.process.returncode}. "
                        f"See {self.log_file.name}."
                    )
                if time.perf_counter() - started > self.start_timeout:
                    raise ServerError("Server did not become ready in time.")
                time.sleep(0.05)
            self.load_time = time.perf_counter() - started
            if self.backend == "vulkan":
                offloaded, total = self.offloaded_layers()
                if total == 0 or offloaded != total:
                    raise ServerError(f"Only {offloaded} of {total} layers are on the GPU.")
        except BaseException:
            self.stop()
            raise

    def stop(self) -> None:
        if self.process is None:
            return
        if self.process.poll() is None:
            self.process.terminate()
            try:
                self.process.wait(timeout=15)
            except subprocess.TimeoutExpired:
                self.process.kill()
                self.process.wait()
        self.process = None

    def __enter__(self) -> LlamaServer:
        self.start()
        return self

    def __exit__(self, *_: object) -> None:
        self.stop()

    def _is_healthy(self) -> bool:
        connection = http.client.HTTPConnection(LOCAL_ADDRESS, self.port, timeout=2)
        try:
            connection.request("GET", "/health")
            return connection.getresponse().status == 200
        except (OSError, http.client.HTTPException):
            return False
        finally:
            connection.close()

    def log_text(self) -> str:
        return self.log_file.read_text("utf-8", "replace") if self.log_file.exists() else ""

    def offloaded_layers(self) -> tuple[int, int]:
        """Layers on the GPU and total layers, as reported in the server log."""
        return parse_offloaded_layers(self.log_text())


def parse_offloaded_layers(log: str) -> tuple[int, int]:
    match = re.search(r"offloaded (\d+)/(\d+) layers to GPU", log)
    return (int(match[1]), int(match[2])) if match else (0, 0)
