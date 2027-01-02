"""Start the small embedding server for the handbook search, and keep it running until Ctrl+C.

    python -m scripts.run_embedding_server

It runs on the CPU. The vectors of the passages are made first if they are missing, or if they
belong to another model or other passages. Without this server, the backend searches by words only.
"""

from __future__ import annotations

import time

from backend.app.config import EMBEDDING_INDEX, load_settings
from backend.app.llm.server import port_in_use
from backend.app.main import CORPUS_FILE
from backend.app.rag.corpus import load_corpus
from backend.app.rag.embeddings import Embedder, EmbeddingError, make_index
from experiments.retrieval.embeddings import server


def main() -> None:
    port = load_settings().embedding_port
    if port_in_use(port):
        raise SystemExit(f"Port {port} is already used. Is this server running already?")
    try:
        with server(port) as process:
            vectors = make_index(EMBEDDING_INDEX, load_corpus(CORPUS_FILE),
                                 Embedder(port, timeout=30))
            print(f"Ready with {len(vectors)} passages at http://127.0.0.1:{port}. "
                  "Press Ctrl+C to stop.", flush=True)
            while process.poll() is None:
                time.sleep(0.5)
            raise SystemExit("The embedding server stopped unexpectedly.")
    except EmbeddingError as error:
        raise SystemExit(f"Could not start: {error}") from None
    except KeyboardInterrupt:
        print("Stopped.")


if __name__ == "__main__":
    main()
