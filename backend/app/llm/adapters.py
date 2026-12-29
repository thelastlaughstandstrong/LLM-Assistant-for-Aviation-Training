"""Find a fine-tuned LoRA adapter on this computer and check that it fits the model.

An adapter is a folder in adapters/ with the weights and the record of the training run.
Only the person who starts the server chooses it: API clients cannot.
"""

from __future__ import annotations

import hashlib
import json
import re
from pathlib import Path


class AdapterError(RuntimeError):
    """The adapter is missing, damaged or made for another model."""


def adapter_alias(model: str, adapter: str) -> str:
    """The model name that the server reports, for example qwen3-4b-q4+pilot-1."""
    return f"{model}+{adapter}"


def find_adapter(folder: Path, name: str, original_model: str) -> Path:
    if not re.fullmatch(r"[A-Za-z0-9][A-Za-z0-9._-]*", name):
        raise AdapterError(f"{name!r} is not a folder name.")
    file, record_file = folder / name / "adapter.gguf", folder / name / "run.json"
    for path in (file, record_file):
        if not path.is_file():
            raise AdapterError(f"{name}/{path.name} was not found in {folder.name}/.")
    try:
        record = json.loads(record_file.read_text("utf-8"))
        base, expected = record["config"]["base_model"]["id"], record["files"][file.name]
    except (ValueError, KeyError, TypeError):
        raise AdapterError(f"{name}/run.json is not a valid record of a training run.") from None
    if base != original_model:
        raise AdapterError(f"{name} was trained for {base}, not for {original_model}.")
    if hashlib.sha256(file.read_bytes()).hexdigest() != expected:
        raise AdapterError(f"{name}/adapter.gguf is not the file that the training run made.")
    return file
