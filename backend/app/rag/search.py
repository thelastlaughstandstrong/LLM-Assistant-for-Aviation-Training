"""The application's handbook search: hybrid if the embedding server answers, otherwise BM25.

Every result says which method found it, and why if it was not the preferred one.
"""

from __future__ import annotations

import logging
import time
from collections.abc import Sequence
from dataclasses import dataclass
from pathlib import Path

from backend.app.rag.bm25 import BM25Retriever, SearchResult
from backend.app.rag.corpus import Passage
from backend.app.rag.embeddings import Embedder, EmbeddingError, read_index
from backend.app.rag.hybrid import (
    FUSION_K, LEXICAL_SETTINGS, Hybrid, Lexical, Semantic,
)

logger = logging.getLogger(__name__)
# Lower than in the comparison of docs/RETRIEVAL.md (0.66 and 0.25), where too many questions that
# the handbook answers found nothing. Chosen on already used questions: see docs/EVIDENCE.md.
MIN_COSINE = 0.62
MIN_COVERAGE = 0.2
RETRY_AFTER = 15.0  # seconds without another attempt, so that each question does not wait


@dataclass(frozen=True)
class Found:
    results: list[SearchResult]
    method: str  # "hybrid", "bm25" or "none"
    fallback: str | None = None  # why the preferred method was not used


class HandbookSearch:
    """With `required`, a missing embedding server is an error instead of a reason for BM25.
    Experiments use this, so that two methods are never mixed in one result."""

    def __init__(self, passages: Sequence[Passage], embedder: Embedder | None = None,
                 index: Path | None = None, required: bool = False,
                 bm25: BM25Retriever | None = None) -> None:
        self.passages = list(passages)
        self.embedder, self.index, self.required = embedder, index, required
        self.bm25 = bm25 or BM25Retriever(self.passages)
        self.lexical = Lexical(self.passages, **LEXICAL_SETTINGS | {"min_coverage": MIN_COVERAGE})
        self.vectors: list[list[float]] | None = None
        self.retry_at, self.problem = 0.0, ""

    def search(self, question: str, limit: int) -> Found:
        if self.embedder is None:
            return Found(self.bm25.search(question, limit), "bm25")
        if time.monotonic() >= self.retry_at:
            try:
                return Found(self._hybrid(question, limit), "hybrid")
            except EmbeddingError as error:
                if self.required:
                    raise
                self.problem, self.retry_at = str(error), time.monotonic() + RETRY_AFTER
                logger.warning("Handbook search falls back to BM25: %s", error)
        return Found(self.bm25.search(question, limit), "bm25", self.problem)

    def _hybrid(self, question: str, limit: int) -> list[SearchResult]:
        if self.vectors is None:
            if self.index is None:
                raise EmbeddingError("no file with vectors is set")
            self.vectors = read_index(self.index, self.passages)
        semantic = Semantic(self.passages, self.vectors, self.embedder.embed_question,
                            MIN_COSINE, names=True)
        # Both are needed twice, for the ranking and for the strength of the evidence.
        cosines, evidence = semantic.cosines(question), self.lexical.evidence(question)
        semantic.cosines = lambda _: cosines
        lexical = Lexical.__new__(Lexical)
        lexical.__dict__ = {**self.lexical.__dict__, "evidence": lambda _: evidence}
        scored = Hybrid(lexical, semantic, FUSION_K, gate="both").scores(question)
        results = [SearchResult(passage, score, coverage, cosine)
                   for passage, (score, strong), (_, coverage), cosine
                   in zip(self.passages, scored, evidence, cosines) if strong and score > 0]
        results.sort(key=lambda result: (-result.score, result.passage.id))
        return results[:limit]
