"""The methods that the experiment compares, with one interface.

R0 is the earlier search of the application, called unchanged. R1 to R3 are in
backend/app/rag/hybrid.py, because the application uses R3.
"""

from __future__ import annotations

from collections.abc import Sequence

from backend.app.rag.bm25 import BM25Retriever
from backend.app.rag.corpus import Passage
from backend.app.rag.hybrid import (
    Hybrid, Lexical, Retriever, Scored, Semantic, handbook_names,
)

__all__ = ["Existing", "Hybrid", "Lexical", "Retriever", "Semantic", "handbook_names"]


class Existing(Retriever):
    """R0: the application's BM25, called unchanged."""

    def __init__(self, passages: Sequence[Passage]) -> None:
        self.passages = passages
        self.gated, self.open = BM25Retriever(passages), BM25Retriever(passages, min_coverage=0)

    def scores(self, question: str) -> Scored:
        strong = {r.passage.id for r in self.gated.search(question, len(self.passages))}
        found = {r.passage.id: r.score for r in self.open.search(question, len(self.passages))}
        return [(found.get(p.id, 0.0), p.id in strong) for p in self.passages]
