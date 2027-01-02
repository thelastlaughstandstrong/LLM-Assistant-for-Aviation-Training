"""BM25 keyword search, written out in full because the corpus is small.

A passage scores higher when it contains more of the question's words, when those
words are rare in the handbook, and when the passage is not long.
"""

from __future__ import annotations

import math
import re
from collections import Counter
from collections.abc import Sequence
from dataclasses import dataclass

from backend.app.rag.corpus import Passage

# Words that say nothing about the topic of a question.
STOPWORDS = frozenset("""
a about after again all also am an and any are as at be because been before being between both but
by can could did do does doing during each else ever every for from get give had has have having he
her here him his how i if in into is it its just know let like may me mean means might more most my
no nor not now of off on once only or other our out over own please really same say says she should
so some such tell than that the their them then there these they this those through to too under
until up us use used uses using very was way long many much take takes we were what when where which while who why will with
would you your explain describe aircraft airplane plane trainee pilot
""".split())

# The trainee's words and the handbook's words for the same thing.
SYNONYMS = {
    "vsi": ("vertical", "speed", "indicator"), "vvi": ("vertical", "speed", "indicator"),
    "asi": ("airspeed", "indicator"), "ias": ("indicated", "airspeed"),
    "tas": ("true", "airspeed"), "aoa": ("angle", "attack"),
}


def stem(word: str) -> str:
    """Remove common endings, so that "climbing" matches "climbs"."""
    for ending in ("ings", "ing", "ies", "ied", "ed", "es", "s"):
        if word.endswith(ending) and len(word) - len(ending) >= 3 and not word.endswith("ss"):
            word = word[:-len(ending)] + ("y" if ending in ("ies", "ied") else "")
            break
    if len(word) > 4 and word[-1] == word[-2] and word[-1] not in "ls":
        word = word[:-1]  # "stopping" becomes "stopp", then "stop"
    return word[:-1] if len(word) > 4 and word.endswith("e") else word


def tokenise(text: str) -> list[str]:
    tokens = []
    for word in re.findall(r"[a-z]+|\d+(?:\.\d+)?", text.lower()):
        for part in (word, *SYNONYMS.get(word, ())):
            if part not in STOPWORDS and (len(part) > 1 or part.isdigit()):
                tokens.append(stem(part))
    return tokens


@dataclass(frozen=True)
class SearchResult:
    """The hybrid search also says how strong the evidence is: the share of the question's words
    that the passage covers, and the similarity of their meanings. Neither is a probability."""

    passage: Passage
    score: float
    coverage: float | None = None
    cosine: float | None = None


class BM25Retriever:
    """`k1` limits the gain from repeating a word; `b` sets the penalty for length.

    A passage is returned only if it contains words that carry at least
    `min_coverage` of the question's total weight. The weight of a word is its
    rarity, and a word missing from the handbook counts as the rarest. An unrelated
    question therefore returns nothing instead of the least bad passage.
    """

    def __init__(
        self, passages: Sequence[Passage], k1: float = 1.5, b: float = 0.75,
        min_coverage: float = 0.25,
    ) -> None:
        self.passages = list(passages)
        self.k1, self.b, self.min_coverage = k1, b, min_coverage
        # Section titles are searchable too.
        self.counts = [Counter(tokenise(f"{p.section}\n{p.text}")) for p in self.passages]
        self.lengths = [sum(count.values()) for count in self.counts]
        self.average_length = sum(self.lengths) / len(self.lengths)
        self.document_frequency = Counter(word for count in self.counts for word in count)

    def weight(self, word: str) -> float:
        n = self.document_frequency[word]
        return math.log(1 + (len(self.passages) - n + 0.5) / (n + 0.5))

    def search(self, query: str, limit: int) -> list[SearchResult]:
        words = sorted(set(tokenise(query)))
        total = sum(self.weight(word) for word in words)
        results = []
        for passage, counts, length in zip(self.passages, self.counts, self.lengths):
            matched = [word for word in words if counts[word]]
            if not matched or sum(map(self.weight, matched)) < self.min_coverage * total:
                continue
            scale = self.k1 * (1 - self.b + self.b * length / self.average_length)
            score = sum(self.weight(word) * counts[word] * (self.k1 + 1) / (counts[word] + scale)
                        for word in matched)
            results.append(SearchResult(passage, score))
        results.sort(key=lambda result: (-result.score, result.passage.id))
        return results[:limit]
