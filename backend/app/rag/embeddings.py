"""Sentence embeddings from a second, small llama.cpp server on the CPU.

No Python package is needed. Vectors of the passages are made once and kept in a file that names
the model and the passages it was made from, so vectors of another version are never used.
"""

from __future__ import annotations

import hashlib
import http.client
import json
import math
from collections.abc import Sequence
from pathlib import Path

from backend.app.rag.corpus import Passage

MODEL = {
    "name": "bge-small-en-v1.5-q8",  # the server reports this name
    "file": "bge-small-en-v1.5-q8_0.gguf",
    "url": "https://huggingface.co/CompendiumLabs/bge-small-en-v1.5-gguf/resolve/"
           "d32f8c040ea3b516330eeb75b72bcc2d3a780ab7/bge-small-en-v1.5-q8_0.gguf",
    "sha256": "ec38e8da142596baa913124ae50550de284b6916bf59577ef2f0cb9660c2f514",
    "original_model": "BAAI/bge-small-en-v1.5",
    "licence": "MIT",
}
# The model card asks for this text before a question, and for none before a passage.
QUERY_PREFIX = "Represent this sentence for searching relevant passages: "
SERVER_OPTIONS = ["--embedding", "--pooling", "cls", "--ctx-size", "512", "--batch-size", "512",
                  "--ubatch-size", "512", "--parallel", "1", "--threads", "4", "--offline",
                  "--alias", MODEL["name"]]
CONNECT_TIMEOUT = 0.5


class EmbeddingError(RuntimeError):
    """No usable embedding. The message says why."""


class Embedder:
    """Asks the local embedding server. It checks once that the right model is running."""

    def __init__(self, port: int, host: str = "127.0.0.1", timeout: float = 2.0) -> None:
        self.host, self.port, self.timeout = host, port, timeout
        self.checked = False

    def _request(self, method: str, path: str, body: object = None) -> dict:
        connection = http.client.HTTPConnection(self.host, self.port, timeout=CONNECT_TIMEOUT)
        try:
            connection.connect()
        except OSError as error:  # Windows retries a closed port until the timeout
            raise EmbeddingError("the embedding server is not running") from error
        try:
            connection.sock.settimeout(self.timeout)
            connection.request(method, path, None if body is None else json.dumps(body),
                               {"Content-Type": "application/json"})
            response = connection.getresponse()
            data = response.read()
            if response.status != 200:
                raise EmbeddingError(f"the embedding server returned {response.status}")
            return json.loads(data)
        except TimeoutError as error:
            raise EmbeddingError("the embedding server did not answer in time") from error
        except (OSError, http.client.HTTPException) as error:
            raise EmbeddingError("the connection to the embedding server was lost") from error
        except ValueError as error:
            raise EmbeddingError("the embedding server sent an unreadable answer") from error
        finally:
            connection.close()

    def check(self) -> None:
        model = self._request("GET", "/props").get("model_alias")
        if model != MODEL["name"]:
            raise EmbeddingError(f"the embedding server runs another model, {model!r}")
        self.checked = True

    def embed(self, text: str) -> list[float]:
        try:
            if not self.checked:
                self.check()
            answer = self._request("POST", "/v1/embeddings", {"input": text})
            vector = [float(value) for value in answer["data"][0]["embedding"]]
            length = math.sqrt(math.sumprod(vector, vector))
            return [value / length for value in vector]
        except EmbeddingError:
            self.checked = False  # another server may be running next time
            raise
        except (KeyError, IndexError, TypeError, ValueError, ZeroDivisionError) as error:
            raise EmbeddingError("the embedding server sent an unusable vector") from error

    def embed_question(self, question: str) -> list[float]:
        return self.embed(QUERY_PREFIX + question)


def passage_text(passage: Passage) -> str:
    return f"{passage.section}\n{passage.text}"


def index_key(passages: Sequence[Passage]) -> str:
    """Changes with the model file, and with the text or the order of the passages."""
    return hashlib.sha256(json.dumps(
        [MODEL["sha256"], [passage_text(p) for p in passages]]).encode()).hexdigest()


def read_index(path: Path, passages: Sequence[Passage]) -> list[list[float]]:
    try:
        stored = json.loads(path.read_text("utf-8"))
        if stored["key"] != index_key(passages):
            raise EmbeddingError("the stored vectors belong to another model or other passages")
        vectors = stored["vectors"]
        if len(vectors) != len(passages) or len({len(v) for v in vectors}) != 1:
            raise EmbeddingError("the stored vectors are incomplete")
        return vectors
    except FileNotFoundError as error:
        raise EmbeddingError("the vectors of the passages have not been made yet") from error
    except (ValueError, KeyError, TypeError) as error:
        raise EmbeddingError("the stored vectors are unreadable") from error


def make_index(path: Path, passages: Sequence[Passage], embedder: Embedder) -> list[list[float]]:
    """Read the stored vectors, or make them if they are missing or outdated."""
    try:
        return read_index(path, passages)
    except EmbeddingError:
        pass
    vectors = [[round(value, 6) for value in embedder.embed(passage_text(p))] for p in passages]
    path.parent.mkdir(parents=True, exist_ok=True)
    partial = path.with_name(path.name + ".part")
    partial.write_text(json.dumps({"key": index_key(passages), "model": MODEL["name"],
                                   "vectors": vectors}), "utf-8")
    partial.replace(path)
    return vectors
