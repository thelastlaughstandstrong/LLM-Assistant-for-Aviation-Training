"""Search the handbook by words and by meaning, and combine both rankings.

`Lexical` is BM25 that also knows other names for the same thing, `Semantic` compares sentence
embeddings, and `Hybrid` merges the two. They were compared in docs/RETRIEVAL.md as R1, R2 and R3.
"""

from __future__ import annotations

import math
import re
from collections import Counter
from collections.abc import Callable, Sequence

from backend.app.rag.bm25 import STOPWORDS, stem, tokenise
from backend.app.rag.corpus import Passage

# Chosen on development questions only. experiments/retrieval/settings.json records the choice.
LEXICAL_SETTINGS = {"k1": 1.2, "b": 0.3, "title": 3, "related": 0.5, "min_coverage": 0.25}
MIN_COSINE = 0.66
FUSION_K = 60

Scored = list[tuple[float, bool]]  # one (ranking score, strong enough) for each passage


class Retriever:
    passages: Sequence[Passage]

    def scores(self, question: str) -> Scored:
        raise NotImplementedError

    def rank(self, question: str, gated: bool = True) -> list[str]:
        scored = self.scores(question)
        order = sorted((i for i, (score, strong) in enumerate(scored)
                        if score > 0 and (strong or not gated)),
                       key=lambda i: (-scored[i][0], self.passages[i].id))
        return [self.passages[i].id for i in order]

    def search(self, question: str, limit: int = 3) -> list[str]:
        return self.rank(question)[:limit]


# R1. Each line: names for one thing. The first is the handbook's. Sources: abbreviations that the
# chapter defines, and common aviation names that it does not use.
SAME = """
vertical speed indicator | vsi | vvi | vertical velocity indicator
airspeed indicator | asi | airspeed gauge
indicated airspeed | ias | kias
calibrated airspeed | cas | kcas
true airspeed | tas | ktas
groundspeed | gs | ground speed
angle of attack | aoa
never exceed speed | vne
attitude indicator | artificial horizon | gyro horizon
heading indicator | directional gyro | direction indicator | dg
inclinometer | slip ball | balance ball
altimeter setting | qnh | kollsman
electronic flight display | efd | glass cockpit
primary flight display | pfd
multi function display | mfd
air data computer | adc
attitude and heading reference system | ahrs
horizontal situation indicator | hsi
outside air temperature | oat
above ground level | agl
mean sea level | msl
variation | declination
vacuum | suction
"""
# The same idea in everyday words. Only added to a question, with less weight.
RELATED = {
    "blocked": "blockage clogged obstructed", "clogged": "blocked blockage",
    "iced": "ice moisture blocked", "ice": "moisture blocked", "stuck": "freeze blocked",
    "height": "altitude", "high": "altitude", "gauge": "indicator", "dial": "indicator altimeter",
    "fast": "speed", "fastest": "maximum exceed speed", "speed": "airspeed", "knob": "setting",
    "drift": "precession creeps", "wander": "drift creeps", "hot": "temperature warmer",
    "cold": "temperature colder", "colder": "temperature", "warm": "temperature",
    "swing": "oscillation", "swinging": "oscillation", "foot": "rudder", "feet": "rudder",
    "north": "northerly", "south": "southerly", "accelerate": "acceleration",
    "lag": "lags", "delay": "lag", "settle": "stabilizes lag", "runway": "takeoff",
}
MORE_STOPWORDS = frozenset("show shows showing shown happen happens work works difference between "
                           "compare important help helps get gets go goes make makes".split())


def _names() -> tuple[re.Pattern[str], dict[str, str]]:
    joined = {}
    for line in SAME.strip().splitlines():
        names = [name.strip() for name in line.split("|")]
        for name in names:
            joined[name] = names[0]
    longest_first = sorted(joined, key=len, reverse=True)
    return re.compile(r"\b(" + "|".join(map(re.escape, longest_first)) + r")s?\b"), joined


_NAME, _JOINED = _names()


def handbook_names(text: str) -> str:
    text = _NAME.sub(lambda match: f" {_JOINED[match[1]]} ", text.lower().replace("-", " "))
    return " ".join(text.split())


def words_of(text: str) -> list[str]:
    """Like the application's tokeniser, after writing every name the handbook's way."""
    skipped = {stem(word) for word in MORE_STOPWORDS}
    return [token for token in tokenise(handbook_names(text)) if token not in skipped]


class Lexical(Retriever):
    """R1: BM25 with names, related words and a separate weight for section titles."""

    def __init__(self, passages: Sequence[Passage], k1: float = 1.5, b: float = 0.75,
                 title: int = 1, related: float = 0.5, min_coverage: float = 0.25) -> None:
        self.passages = passages
        self.k1, self.b, self.related, self.min_coverage = k1, b, related, min_coverage
        self.counts = [Counter(words_of(f"{p.section}\n" * title + p.text)) for p in passages]
        self.lengths = [sum(count.values()) for count in self.counts]
        self.average = sum(self.lengths) / len(self.lengths)
        self.frequency = Counter(word for count in self.counts for word in count)

    def weight(self, word: str) -> float:
        n = self.frequency[word]
        return math.log(1 + (len(self.passages) - n + 0.5) / (n + 0.5))

    def alternatives(self, question: str) -> dict[str, set[str]]:
        """The words of the question, each with its related words."""
        found: dict[str, set[str]] = {word: set() for word in words_of(question)}
        for raw in re.findall(r"[a-z]+", question.lower()):
            if raw in RELATED and raw not in STOPWORDS and stem(raw) in found:
                found[stem(raw)] |= set(words_of(RELATED[raw])) - {stem(raw)}
        return found

    def evidence(self, question: str) -> list[tuple[float, float]]:
        """For each passage: its score, and the share of the question's weight that it covers."""
        alternatives = self.alternatives(question)
        total = sum(map(self.weight, alternatives))
        found = []
        for counts, length in zip(self.counts, self.lengths):
            scale = self.k1 * (1 - self.b + self.b * length / self.average)

            def value(word: str) -> float:
                count = counts[word]
                return self.weight(word) * count * (self.k1 + 1) / (count + scale)

            score = covered = 0.0
            for word, others in alternatives.items():
                # A related word counts for less, and only the best one counts.
                other = max((value(o) for o in others), default=0.0) * self.related
                score += max(value(word), other)
                covered += self.weight(word) * (
                    1 if counts[word] else self.related if other else 0)
            found.append((score, covered / total if total else 0.0))
        return found

    def coverage(self, question: str, ids: Sequence[str]) -> float:
        """The share of the question's weight that these passages cover together."""
        words = {word for passage, counts in zip(self.passages, self.counts)
                 if passage.id in ids for word in counts}
        alternatives = self.alternatives(question)
        total = sum(map(self.weight, alternatives))
        covered = sum(self.weight(word) * (1 if word in words else self.related if others & words
                                           else 0) for word, others in alternatives.items())
        return covered / total if total else 0.0

    def scores(self, question: str) -> Scored:
        return [(score, covered > 0 and covered >= self.min_coverage)
                for score, covered in self.evidence(question)]


Embed = Callable[[str], Sequence[float]]


class Semantic(Retriever):
    """R2: cosine similarity. Vectors have length 1, so this is a dot product over 98 rows.
    With `names` (R2n), "Vne" is first written as "never exceed speed", as in R1."""

    def __init__(self, passages: Sequence[Passage], vectors: Sequence[Sequence[float]],
                 embed: Embed, min_cosine: float = 0.0, names: bool = False) -> None:
        self.passages, self.vectors = passages, vectors
        self.embed, self.min_cosine, self.names = embed, min_cosine, names

    def cosines(self, question: str) -> list[float]:
        query = self.embed(handbook_names(question) if self.names else question)
        return [math.sumprod(query, vector) for vector in self.vectors]

    def scores(self, question: str) -> Scored:
        return [(cosine, cosine >= self.min_cosine) for cosine in self.cosines(question)]


class Hybrid(Retriever):
    """R3: Reciprocal Rank Fusion. It adds 1 / (k + rank) from both lists, so BM25 scores and
    cosines, which have different scales, never need to be converted into each other.
    `gate` says which evidence must be strong: "semantic", "either" or "both"."""

    def __init__(self, lexical: Retriever, semantic: Semantic, k: int = 60,
                 gate: str = "semantic") -> None:
        self.passages = semantic.passages
        self.lexical, self.semantic, self.k, self.gate = lexical, semantic, k, gate

    def scores(self, question: str) -> Scored:
        lists = [self.lexical.scores(question), self.semantic.scores(question)]
        fused = [0.0] * len(self.passages)
        for scored in lists:
            order = sorted((i for i, (score, _) in enumerate(scored) if score > 0),
                           key=lambda i: (-scored[i][0], self.passages[i].id))
            for rank, i in enumerate(order, start=1):
                fused[i] += 1 / (self.k + rank)
        gates = {"semantic": lambda a, b: b, "either": lambda a, b: a or b,
                 "both": lambda a, b: a and b}
        strong = gates[self.gate]
        return [(score, strong(a[1], b[1])) for score, a, b in zip(fused, *lists)]
