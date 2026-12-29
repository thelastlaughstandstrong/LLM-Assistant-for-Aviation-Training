"""Folders and pinned files of the local inference server."""

from __future__ import annotations

import json
import os
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parents[2]
CONFIG_FILE = Path(__file__).with_name("config.json")
LOG_DIR = ROOT / "logs"


def models_dir() -> Path:
    return Path(os.environ.get("AEROTUTOR_MODELS_DIR") or ROOT / "models")


def adapters_dir() -> Path:
    return Path(os.environ.get("AEROTUTOR_ADAPTERS_DIR") or ROOT / "adapters")


def runtime_dir() -> Path:
    return Path(os.environ.get("AEROTUTOR_RUNTIME_DIR") or ROOT / "runtime")


def load_config() -> dict[str, Any]:
    return json.loads(CONFIG_FILE.read_text("utf-8"))


def executable(config: dict[str, Any], backend: str, name: str = "llama-server") -> Path:
    return runtime_dir() / config["runtime"]["variants"][backend]["directory"] / f"{name}.exe"
