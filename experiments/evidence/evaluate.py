"""Compare four ways to use the handbook, up to the point where a model writes the answer.

    python -m experiments.evidence.evaluate                     questions used for tuning
    python -m experiments.evidence.evaluate --set heldout       the held-out questions of Phase 3
    python -m experiments.evidence.evaluate --set final         the frozen final questions
    python -m experiments.evidence.evaluate --set final --only C0 C1 C2    without the model

C0  BM25 as before, for every question, no check
C1  routing and hybrid search, no check
C2  the same, evidence checked by rules
C3  the same, evidence checked by the base model (needs the inference server)

It calls the application's own code. No answers are written or judged here.
"""

from __future__ import annotations

import argparse
import dataclasses
import hashlib
import json
import math
import statistics
import time
from collections import Counter
from pathlib import Path

from backend.app.config import EMBEDDING_INDEX, load_settings
from backend.app.llm.client import LlamaCppClient
from backend.app.rag.corpus import load_corpus
from backend.app.rag.search import HandbookSearch
from backend.app.services.copilot import Configuration, prepare
from backend.app.services.evidence import EvidenceCheck
from backend.app.services.scope import is_out_of_scope
from experiments.local_inference.common import ROOT
from experiments.retrieval import embeddings

FOLDER = Path(__file__).parent
CONFIGURATIONS = {
    "C0": Configuration(routing=False),
    "C1": Configuration(),
    "C2": Configuration(evidence=EvidenceCheck.RULES),
    "C3": Configuration(evidence=EvidenceCheck.MODEL),
}
JUDGED = {"supported": "full", "conflicting": "full", "partial": "partial",
          "related_only": "none", "missing": "none"}
LEVEL = {"none": 0, "partial": 1, "full": 2}


def load_questions(name: str) -> list[dict]:
    def read(path: str) -> list[dict]:
        return json.loads((FOLDER.parent / path).read_text("utf-8"))

    if name != "development":
        return read(f"evidence/{name}.json")
    questions = read("evidence/development.json")
    for item in read("retrieval/development.json") + read("retrieval/heldout.json"):
        telemetry = item["category"] == "telemetry_only"
        questions.append({**item, "unsupported": [], "route": (
            "telemetry" if telemetry else "outside" if item["category"] == "outside"
            else "handbook"), "support": ("not needed" if telemetry else
                                          "full" if item["needs"] else "none")})
    return questions


def established(item: dict, ids: list[str]) -> str:
    """What the passages that were found can establish, according to the labels."""
    found = [bool(set(need) & set(ids)) for need in item["needs"]]
    if not any(found):
        return "none"
    return "full" if all(found) and item["support"] == "full" else "partial"


def measure(questions: list[dict], configuration: Configuration, search: HandbookSearch,
            client: LlamaCppClient) -> list[dict]:
    rows = []
    for item in questions:
        started = time.perf_counter()
        result = prepare(item["question"], configuration, search, 3, client)
        total = time.perf_counter() - started
        check = result.assessment
        found = [r.passage.id for r in result.search.results]
        rows.append({
            "id": item["id"], "route": result.route and result.route.value,
            "method": result.search.method, "found": found,
            "supplied": [r.passage.id for r in result.passages],
            "judged": check and JUDGED[check.support.value], "verdict": check and check.support.value,
            "unsupported": check and list(check.unsupported), "problem": check and check.problem,
            "checked_by": check and check.method,
            "search_ms": round((total - (check.time_s if check else 0)) * 1000, 2),
            "check_s": round(check.time_s, 3) if check else 0.0,
            "established": established(item, found),
        })
    return rows


def share(values: list[bool]) -> str:
    """A share with its 95% Wilson interval."""
    n, hits = len(values), sum(values)
    if not n:
        return "-"
    p, z = hits / n, 1.96
    middle, spread = (p + z * z / 2 / n), z * math.sqrt(p * (1 - p) / n + z * z / 4 / n / n)
    low, high = ((middle + side * spread) / (1 + z * z / n) for side in (-1, 1))
    return f"{hits}/{n} {p:.0%} [{low:.0%}-{high:.0%}]"


def summary(questions: list[dict], rows: list[dict]) -> dict[str, str]:
    pairs = list(zip(questions, rows))
    handbook = [(q, r) for q, r in pairs if q["support"] != "not needed"]
    answerable = [(q, r) for q, r in handbook if q["support"] != "none"]
    unsupported = [(q, r) for q, r in handbook if q["support"] == "none"]

    def declines(row: dict) -> bool:
        """Whether the trainee is told that the handbook does not answer this. A question that is
        wrongly taken for one about readings is neither accepted nor declined: a model answers."""
        return row["judged"] == "none"

    def accepts(row: dict) -> bool:
        """Whether the handbook part is answered with the passages that were found."""
        return row["judged"] is None and row["route"] != "telemetry" or row["judged"] in (
            "full", "partial")

    right = sum(accepts(r) for _, r in answerable)
    precision = right / (right + sum(not declines(r) for _, r in unsupported))
    recall = right / len(answerable)
    checked = [r for _, r in handbook if r["judged"]]
    lines = {}
    if any(r["route"] for r in rows):
        by_cues = [(q["route"].replace("outside", "handbook"),
                    r["route"].replace("outside", "handbook")) for q, r in pairs]
        lines["route, three kinds"] = share([a == b for a, b in by_cues])
        lines["  harmful: handbook needed, not searched"] = str(
            sum(a != "telemetry" and b == "telemetry" for a, b in by_cues))
        lines["  outside recognised by the search"] = share(
            [r["route"] == "outside" for q, r in pairs if q["route"] == "outside"])
    lines |= {
        "needed passages found": f"{statistics.fmean(len([1 for n in q['needs'] if set(n) & set(r['found'])]) / len(q['needs']) for q, r in answerable):.3f}",
        "needed passages supplied": f"{statistics.fmean(len([1 for n in q['needs'] if set(n) & set(r['supplied'])]) / len(q['needs']) for q, r in answerable):.3f}",
        "passages supplied without need": str(sum(
            len(r["supplied"]) for q, r in pairs if not q["needs"])),
        "answerable: precision": f"{precision:.3f}", "answerable: recall": f"{recall:.3f}",
        "answerable: F1": f"{2 * precision * recall / (precision + recall):.3f}",
        "unsupported questions rejected": share([declines(r) for _, r in unsupported]),
        "legitimate questions accepted": share(
            [accepts(r) for _, r in answerable]
            + [r["judged"] in (None, "full", "partial") or r["route"] == "combined"
               for q, r in pairs if q["support"] == "not needed"]),
        "answerable, but refused or not searched": str(sum(not accepts(r) for _, r in answerable)),
    }
    if checked:
        over = [LEVEL[r["judged"]] > LEVEL[r["established"]] for r in checked]
        under = [LEVEL[r["judged"]] < LEVEL[r["established"]] for r in checked]
        lines |= {
            "sufficiency judged right": share([not (a or b) for a, b in zip(over, under)]),
            "  judged too much": str(sum(over)), "  judged too little": str(sum(under)),
            "partial recognised as partial": share([r["judged"] == "partial" for r in checked
                                                    if r["established"] == "partial"]),
            "model checks replaced by rules": str(sum(bool(r["problem"]) for r in checked)),
        }
    searched = [r["search_ms"] for r in rows if r["method"] != "none"]
    times = sorted(r["check_s"] for r in rows if r["judged"])
    lines["routing and search, median ms"] = f"{statistics.median(searched):.1f}"
    if times:
        lines["check, median / 95% / max s"] = (
            f"{statistics.median(times):.3f} / {times[int(len(times) * 0.95)]:.3f} / {times[-1]:.3f}")
    return lines


def show(summaries: dict[str, dict[str, str]]) -> None:
    labels = dict.fromkeys(label for lines in summaries.values() for label in lines)
    print(f"{'':42}" + "".join(f"{name:>25}" for name in summaries))
    for label in labels:
        print(f"{label:42}" + "".join(f"{lines.get(label, '-'):>25}"
                                      for lines in summaries.values()))


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--set", choices=["development", "heldout", "final"],
                        default="development")
    parser.add_argument("--only", nargs="+", choices=list(CONFIGURATIONS),
                        default=list(CONFIGURATIONS))
    parser.add_argument("--questions", action="store_true", help="show each wrong decision")
    parser.add_argument("--save", type=Path, help="write the details to this file")
    parser.add_argument("--rescore", type=Path,
                        help="only calculate the numbers again from a saved file, for example "
                             "after a corrected label")
    arguments = parser.parse_args()
    questions = load_questions(arguments.set)
    if arguments.rescore:
        saved = json.loads(arguments.rescore.read_text("utf-8"))
        for rows in saved["rows"].values():
            if [row["id"] for row in rows] != [q["id"] for q in questions]:
                parser.error("the file belongs to other questions; try another --set")
            for item, row in zip(questions, rows):
                row["established"] = established(item, row["found"])
        saved["summary"] = {name: summary(questions, rows) for name, rows in saved["rows"].items()}
        show(saved["summary"])
        arguments.rescore.write_text(json.dumps(saved, indent=1) + "\n", "utf-8", newline="\n")
        return
    settings = load_settings()
    client = LlamaCppClient(settings.inference_port, settings.context_size, model=settings.model)
    if "C3" in arguments.only:
        client.status()  # an unavailable model is an error here, not a reason for the rules
    corpus = load_corpus(ROOT / "data" / "indexes" / "phak_ch8.json")
    stopped = [q["id"] for q in questions if is_out_of_scope(q["question"])]
    results, summaries = {}, {}
    with embeddings.server():
        embeddings.load_vectors(corpus)
        hybrid = HandbookSearch(corpus, embeddings.EMBEDDER, EMBEDDING_INDEX, required=True)
        for name in arguments.only:
            search = HandbookSearch(corpus) if name == "C0" else hybrid
            results[name] = measure(questions, CONFIGURATIONS[name], search, client)
            summaries[name] = summary(questions, results[name])
    print(f"{len(questions)} questions. Stopped by the operational safeguard: {stopped or 'none'}")
    show(summaries)
    print("Routes, expected > decided:", dict(Counter(
        f"{q['route']} > {r['route']}" for q, r in zip(questions, results.get(
            "C1", next(iter(results.values())))) if q["route"] != r["route"])))
    if arguments.questions:
        for name, rows in results.items():
            for q, r in zip(questions, rows):
                if r["judged"] and q["support"] != "not needed" and r["judged"] != r["established"]:
                    print(f"{name} {q['id']} {q['category']}: judged {r['judged']}, passages "
                          f"establish {r['established']}, label {q['support']} | {q['question']}")
    if arguments.save:
        code = {path: hashlib.sha256((ROOT / path).read_bytes().replace(b"\r\n", b"\n")).hexdigest()
                for path in ("backend/app/services/routing.py", "backend/app/services/evidence.py",
                             "backend/app/rag/hybrid.py", "backend/app/rag/search.py")}
        arguments.save.write_text(json.dumps(
            {"code": code, "configurations": {n: dataclasses.asdict(CONFIGURATIONS[n])
                                              for n in results},
             "summary": summaries, "rows": results}, indent=1) + "\n", "utf-8", newline="\n")


if __name__ == "__main__":
    main()
