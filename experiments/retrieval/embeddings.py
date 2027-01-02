"""The embedding server of the experiment. The client and the index are the application's."""

from __future__ import annotations

import contextlib
import hashlib
import subprocess
import time
from collections.abc import Iterator, Sequence

from backend.app.config import EMBEDDING_INDEX
from backend.app.rag.corpus import Passage
from backend.app.rag.embeddings import MODEL, SERVER_OPTIONS, Embedder, EmbeddingError, make_index
from experiments.local_inference.common import executable, load_config, models_dir

PORT = 8083  # not the application's, so that both can run
EMBEDDER = Embedder(PORT, timeout=30)


def embed_question(question: str) -> list[float]:
    return EMBEDDER.embed_question(question)


@contextlib.contextmanager
def server(port: int = PORT) -> Iterator[subprocess.Popen]:
    path = models_dir() / MODEL["file"]
    if not path.exists():
        raise SystemExit("The embedding model is missing. Run: "
                         "python -m scripts.setup_local_inference --embedding-only")
    if hashlib.sha256(path.read_bytes()).hexdigest() != MODEL["sha256"]:
        raise SystemExit(f"{path} is not the pinned file.")
    process = subprocess.Popen(
        [str(executable(load_config(), "cpu")), "--model", str(path), *SERVER_OPTIONS,
         "--host", "127.0.0.1", "--port", str(port)],
        stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    try:
        for _ in range(300):
            with contextlib.suppress(EmbeddingError):
                Embedder(port).check()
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


def load_vectors(passages: Sequence[Passage]) -> list[list[float]]:
    return make_index(EMBEDDING_INDEX, passages, EMBEDDER)
