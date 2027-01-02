"""Create the FastAPI application.

The backend never starts or stops the inference server. That server runs
separately (scripts/run_inference_server.py), so restarting the backend does
not load the model again.
"""

from __future__ import annotations

import logging
from collections.abc import AsyncIterator
from contextlib import asynccontextmanager
from pathlib import Path

from fastapi import FastAPI
from fastapi.concurrency import run_in_threadpool
from fastapi.responses import FileResponse, PlainTextResponse, Response
from fastapi.staticfiles import StaticFiles

from backend.app.api.errors import add_error_handlers
from backend.app.api.routes import router
from backend.app.api.simulation import router as simulation_router
from backend.app.config import EMBEDDING_INDEX, ROOT, Settings
from backend.app.llm.client import LlamaCppClient, LLMClient, LLMError
from backend.app.rag.corpus import CorpusError, load_corpus
from backend.app.rag.embeddings import Embedder
from backend.app.rag.search import HandbookSearch
from backend.app.simulation.scenario import Scenario, load_scenarios

logger = logging.getLogger(__name__)


SCENARIO_DIR = ROOT / "data/scenarios/development"  # held-out scenarios are never loaded
CORPUS_FILE = ROOT / "data/indexes/phak_ch8.json"
FRONTEND_DIR = ROOT / "frontend/dist"  # created by: npm run build


def load_retriever(settings: Settings) -> HandbookSearch | None:
    embedder = (Embedder(settings.embedding_port) if settings.retrieval_method == "hybrid"
                else None)
    try:
        return HandbookSearch(load_corpus(CORPUS_FILE), embedder, EMBEDDING_INDEX)
    except CorpusError as error:
        logger.warning("Handbook search is off: %s", error)
        logger.warning("Restore data/indexes/phak_ch8.json from the repository.")
        return None


def create_app(
    settings: Settings | None = None, client: LLMClient | None = None,
    scenarios: dict[str, Scenario] | None = None, retriever: HandbookSearch | None = None,
    frontend_dir: Path = FRONTEND_DIR,
) -> FastAPI:
    """Tests pass their own settings, client, scenarios, retriever and page."""
    settings = settings or Settings()
    client = client or LlamaCppClient(
        host=settings.inference_host,
        port=settings.inference_port,
        context_size=settings.context_size,
        timeout=settings.timeout_seconds,
        model=settings.model,
    )

    @asynccontextmanager
    async def lifespan(_: FastAPI) -> AsyncIterator[None]:
        try:
            status = await run_in_threadpool(client.status)
            logger.info("Model %s is ready, context %d tokens", status.model, status.context_size)
        except LLMError as error:
            logger.warning("Model not available: %s", error)
            logger.warning("Start it with: python -m scripts.run_inference_server. "
                           "Questions will then work without restarting the backend.")
        yield

    app = FastAPI(
        title="AeroTutor",
        version="0.1.0",
        description="Educational assistant for simulated flight training. "
                    "Not for real-world flight decisions.",
        lifespan=lifespan,
    )
    app.state.settings = settings
    app.state.client = client
    app.state.scenarios = load_scenarios(SCENARIO_DIR) if scenarios is None else scenarios
    app.state.retriever = load_retriever(settings) if retriever is None else retriever
    add_error_handlers(app)
    app.include_router(router)
    app.include_router(simulation_router)
    # The page may be built after the backend has started, so nothing is checked here.
    app.mount("/assets", StaticFiles(directory=frontend_dir / "assets", check_dir=False),
              name="assets")

    @app.get("/", include_in_schema=False)
    def page() -> Response:
        index = frontend_dir / "index.html"
        if not index.is_file():
            return PlainTextResponse("The web page has not been built. In the frontend folder, "
                                     "run: npm ci, then npm run build. The API works without it.",
                                     status_code=503)
        # The file names of the assets change with each build, so the page must not be kept.
        return FileResponse(index, headers={"Cache-Control": "no-cache"})

    return app
