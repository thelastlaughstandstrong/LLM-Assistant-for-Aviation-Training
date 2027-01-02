"""Sentence embeddings from the pinned llama.cpp program on the CPU. No Python package is needed."""

from __future__ import annotations

import contextlib
import hashlib
import json
import math
import subprocess
import time
import urllib.error
import urllib.request
from collections.abc import Iterator, Sequence
from pathlib import Path

from backend.app.rag.corpus import Passage
from experiments.local_inference.common import ROOT, executable, load_config, models_dir

MODEL = {
    "file": "bge-small-en-v1.5-q8_0.gguf",
    "url": "https://huggingface.co/CompendiumLabs/bge-small-en-v1.5-gguf/resolve/"
           "d32f8c040ea3b516330eeb75b72bcc2d3a780ab7/bge-small-en-v1.5-q8_0.gguf",
    "sha256": "ec38e8da142596baa913124ae50550de284b6916bf59577ef2f0cb9660c2f514",
    "original_model": "BAAI/bge-small-en-v1.5",
    "licence": "MIT",
}
# The model card asks for this text before a question, and for none before a passage.
QUERY_PREFIX = "Represent this sentence for searching relevant passages: "
INDEX = ROOT / "data" / "embeddings" / "phak_ch8.bge-small-q8.json"  # not in Git
PORT = 8083


def request_embedding(text: str, port: int = PORT) -> list[float]:
    request = urllib.request.Request(
        f"http://127.0.0.1:{port}/v1/embeddings", json.dumps({"input": text}).encode(),
        {"Content-Type": "application/json"})
    with urllib.request.urlopen(request, timeout=30) as response:
        vector = json.load(response)["data"][0]["embedding"]
    length = math.sqrt(math.sumprod(vector, vector))
    return [value / length for value in vector]


def embed_question(question: str) -> list[float]:
    return request_embedding(QUERY_PREFIX + question)


@contextlib.contextmanager
def server(port: int = PORT) -> Iterator[subprocess.Popen]:
    path = models_dir() / MODEL["file"]
    if not path.exists():
        raise SystemExit(f"Download {MODEL['url']} to {path} first.")
    if hashlib.sha256(path.read_bytes()).hexdigest() != MODEL["sha256"]:
        raise SystemExit(f"{path} is not the pinned file.")
    process = subprocess.Popen(
        [str(executable(load_config(), "cpu")), "--model", str(path), "--embedding",
         "--pooling", "cls", "--host", "127.0.0.1", "--port", str(port), "--ctx-size", "512",
         "--batch-size", "512", "--ubatch-size", "512", "--parallel", "1", "--threads", "4",
         "--offline"],
        stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    try:
        for _ in range(300):
            with contextlib.suppress(urllib.error.URLError, OSError):
                urllib.request.urlopen(f"http://127.0.0.1:{port}/health", timeout=2)
                break
            if process.poll() is not None:
                raise SystemExit("The embedding server stopped.")
            time.sleep(0.1)
        else:
            raise SystemExit("The embedding server did not start.")
        yield process
    finally:
        process.terminate()
        process.wait()


def passage_text(passage: Passage) -> str:
    return f"{passage.section}\n{passage.text}"


def load_vectors(passages: Sequence[Passage], path: Path = INDEX) -> list[list[float]]:
    """Read the stored vectors, or make them if the passages or the model changed."""
    key = hashlib.sha256(json.dumps(
        [MODEL["sha256"], [passage_text(p) for p in passages]]).encode()).hexdigest()
    if path.exists():
        stored = json.loads(path.read_text("utf-8"))
        if stored["key"] == key:
            return stored["vectors"]
    vectors = [[round(value, 6) for value in request_embedding(passage_text(p))]
               for p in passages]
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps({"key": key, "vectors": vectors}), "utf-8")
    return vectors
