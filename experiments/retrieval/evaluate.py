"""Compare the retrieval methods. The questions and labels are the same for all of them.

    python -m experiments.retrieval.evaluate              development questions
    python -m experiments.retrieval.evaluate --tune       choose settings on them
    python -m experiments.retrieval.evaluate --heldout    frozen questions, for the final comparison
"""

from __future__ import annotations

import argparse
import copy
import functools
import itertools
import json
import random
import statistics
import time
from collections import defaultdict
from pathlib import Path

from backend.app.rag.corpus import load_corpus
from experiments.local_inference.common import ROOT
from experiments.retrieval import embeddings
from experiments.retrieval.methods import Existing, Hybrid, Lexical, Retriever, Semantic

FOLDER = Path(__file__).parent
SETTINGS = FOLDER / "settings.json"
NO_EVIDENCE = ("outside", "insufficient")


def load_questions(name: str) -> list[dict]:
    return json.loads((FOLDER / f"{name}.json").read_text("utf-8"))


def found_share(item: dict, ids: list[str]) -> float:
    """The share of the needed things for which a fitting passage is in `ids`."""
    return statistics.fmean(bool(set(need) & set(ids)) for need in item["needs"])


def measure(retriever: Retriever, questions: list[dict]) -> list[dict]:
    rows = []
    for item in questions:
        ranking = retriever.rank(item["question"], gated=False)
        returned = retriever.search(item["question"])
        row = {"id": item["id"], "category": item["category"], "returned": returned}
        if item["needs"]:
            fitting = {passage for need in item["needs"] for passage in need}
            first = next((n for n, i in enumerate(ranking, 1) if i in fitting), None)
            row |= {"r1": found_share(item, ranking[:1]), "r3": found_share(item, ranking[:3]),
                    "r10": found_share(item, ranking[:10]), "mrr": 1 / first if first else 0.0,
                    "p3": len(fitting & set(ranking[:3])) / 3,
                    "gated_r3": found_share(item, returned)}
        else:
            row["rejected"] = not returned
        rows.append(row)
    return rows


def mean(rows: list[dict], key: str) -> float:
    return statistics.fmean(row[key] for row in rows if key in row)


def objective(rows: list[dict]) -> float:
    """What tuning maximises: finding evidence and rejecting questions without any count the same."""
    return (mean(rows, "gated_r3")
            + statistics.fmean(r["rejected"] for r in rows if r["category"] in NO_EVIDENCE)) / 2


def build(passages, vectors, s: dict) -> dict[str, Retriever]:
    lexical = Lexical(passages, **s["R1"])
    return {
        "R0": Existing(passages), "R1": lexical,
        "R2": Semantic(passages, vectors, cached, **s["R2"]),
        "R2n": Semantic(passages, vectors, cached, **s["R2n"]),
        "R3": Hybrid(Lexical(passages, **s["R1"] | {"min_coverage": s["R3"]["min_coverage"]}),
                     Semantic(passages, vectors, cached, s["R3"]["min_cosine"], s["R3"]["names"]),
                     s["R3"]["k"], s["R3"]["gate"]),
    }


_cache: dict[str, list[float]] = {}


def cached(question: str) -> list[float]:
    if question not in _cache:
        _cache[question] = embeddings.embed_question(question)
    return _cache[question]


def tune(passages, vectors, questions) -> dict:
    """A small grid. Ranking settings are chosen without a limit, then the limit on its own.
    Equal results: the first, which is the setting closest to the existing one."""
    answerable = [q for q in questions if q["needs"]]

    def best(options, make, score, data):
        return max(options, key=lambda o: round(score(measure(make(o), data)), 4))

    def ranking(rows):
        return mean(rows, "r3") + mean(rows, "mrr")

    grid = [dict(zip(("k1", "b", "title", "related"), v)) for v in
            itertools.product((1.5, 1.2, 0.9), (0.75, 0.5, 0.3), (1, 2, 3), (0.5, 0.3, 0.0))]
    r1 = best(grid, lambda o: Lexical(passages, **o), ranking, answerable)
    coverages = [0.25, 0.3, 0.35, 0.4, 0.45, 0.5, 0.55, 0.6]
    cosines = [round(0.5 + n / 100, 2) for n in range(0, 31)]

    # The limits do not change the scores, so the scores are calculated once for each question.
    meanings = {names: Semantic(passages, vectors, cached, names=names) for names in (False, True)}
    for method in meanings.values():
        method.cosines = functools.cache(method.cosines)
    words = Lexical(passages, **r1)
    words.evidence = functools.cache(words.evidence)

    def semantic(cosine, names=False):
        method = copy.copy(meanings[names])
        method.min_cosine = cosine
        return method

    def lexical(coverage):
        method = copy.copy(words)
        method.min_coverage = coverage
        return method

    r1 |= {"min_coverage": best(coverages, lexical, objective, questions)}
    r2 = {"min_cosine": best(cosines, semantic, objective, questions)}
    r2n = {"min_cosine": best(cosines, lambda c: semantic(c, True), objective, questions),
           "names": True}
    # k = 60 is the usual value and is not tuned.
    options = [{"k": 60, "gate": "semantic", "names": n, "min_cosine": c, "min_coverage": 0.25}
               for n in (False, True) for c in cosines]
    options += [{"k": 60, "gate": g, "names": n, "min_cosine": c, "min_coverage": m}
                for g in ("either", "both") for n in (False, True)
                for m in coverages[::2] for c in cosines[::2]]
    r3 = best(options, lambda o: Hybrid(
        lexical(o["min_coverage"]), semantic(o["min_cosine"], o["names"]),
        o["k"], o["gate"]), objective, questions)
    return {"R1": r1, "R2": r2, "R2n": r2n, "R3": r3}


def interval(first: list[dict], second: list[dict], key: str) -> tuple[float, float, float]:
    """Mean paired difference with a 95% bootstrap interval over the questions."""
    differences = [b[key] - a[key] for a, b in zip(first, second) if key in a]
    rng = random.Random(1)
    means = sorted(statistics.fmean(rng.choices(differences, k=len(differences)))
                   for _ in range(5000))
    return statistics.fmean(differences), means[125], means[4874]


def report(results: dict[str, list[dict]], questions: list[dict], show: bool) -> None:
    print(f"{'':28}" + "".join(f"{name:>8}" for name in results))
    lines = [("Ranking alone", None, None), ("  Recall@1", "r1", None), ("  Recall@3", "r3", None),
             ("  Recall@10", "r10", None), ("  MRR", "mrr", None), ("  Precision@3", "p3", None),
             ("With the limit", None, None), ("  Recall@3", "gated_r3", None)]
    for label, key, _ in lines:
        print(f"{label:28}" + ("".join(f"{mean(rows, key):8.3f}" for rows in results.values())
                               if key else ""))
    for category in (*NO_EVIDENCE, "telemetry_only"):
        cells = [[r["rejected"] for r in rows if r["category"] == category]
                 for rows in results.values()]
        print(f"  {'rejected: ' + category:26}" + "".join(f"{sum(c):>5}/{len(c)}" for c in cells))
    print("By category, Recall@3: ranking alone | with the limit")
    for category in dict.fromkeys(q["category"] for q in questions if q["needs"]):
        rows = [[r for r in all_rows if r["category"] == category] for all_rows in results.values()]
        print(f"  {category + ' (' + str(len(rows[0])) + ')':26}"
              + "".join(f"  {mean(r, 'r3'):.2f}|{mean(r, 'gated_r3'):.2f}" for r in rows))
    base = results["R0"]
    print("Difference from R0, with 95% bootstrap interval")
    for name, rows in list(results.items())[1:]:
        for key in ("r3", "mrr", "gated_r3"):
            print("  {} {:9} {:+.3f} [{:+.3f}, {:+.3f}]".format(
                name, key, *interval(base, rows, key)))
    if show:
        for n, item in enumerate(questions):
            states = [f"{rows[n]['gated_r3']:.1f}({rows[n]['r3']:.1f})" if item["needs"]
                      else "none" if rows[n]["rejected"] else "FOUND" for rows in results.values()]
            print(f"{item['id']} {item['category'][:12]:12} {' '.join(f'{s:>8}' for s in states)}"
                  f"  {item['question']}")


def timing(methods: dict[str, Retriever], questions: list[dict]) -> None:
    for name, retriever in methods.items():
        times = []
        for item in questions:
            _cache.clear()
            started = time.perf_counter()
            retriever.search(item["question"])
            times.append((time.perf_counter() - started) * 1000)
        times.sort()
        print(f"  {name}: median {statistics.median(times):.1f} ms, "
              f"95th percentile {times[int(len(times) * 0.95)]:.1f} ms")


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--tune", action="store_true")
    parser.add_argument("--heldout", action="store_true")
    parser.add_argument("--questions", action="store_true", help="show each question")
    parser.add_argument("--save", type=Path, help="write the details to this file")
    arguments = parser.parse_args()
    if arguments.tune and arguments.heldout:
        parser.error("settings are chosen on the development questions only")
    passages = load_corpus(ROOT / "data" / "indexes" / "phak_ch8.json")
    questions = load_questions("heldout" if arguments.heldout else "development")
    with embeddings.server():
        vectors = embeddings.load_vectors(passages)
        if arguments.tune:
            settings = tune(passages, vectors, questions)
            SETTINGS.write_text(json.dumps(settings, indent=1) + "\n", "utf-8")
        settings = json.loads(SETTINGS.read_text("utf-8"))
        print("settings", json.dumps(settings))
        methods = build(passages, vectors, settings)
        results = {name: measure(method, questions) for name, method in methods.items()}
        report(results, questions, arguments.questions)
        print("Time for one search, including the embedding of the question")
        timing(methods, questions)
    if arguments.save:
        arguments.save.write_text(json.dumps(results, indent=1), "utf-8")


if __name__ == "__main__":
    main()
