"""Write the answers of the final evaluation: every configuration, with E3 and with E8.

    python -m experiments.evidence.answers --save answers.json

Needs the inference server with the E8 adapter, and the embedding model. The configurations are
those of evaluate.py. The `R` variants also decline questions about flying procedures, as the
application does. A prompt that two configurations share is answered once, because the settings are
greedy. The answers are not judged here: docs/EVALUATION.md describes how that was done.
"""

from __future__ import annotations

import argparse
import dataclasses
import hashlib
import json
import time
from pathlib import Path

from backend.app.config import EMBEDDING_INDEX, load_settings
from backend.app.llm.client import GenerationResult, LlamaCppClient
from backend.app.main import SCENARIO_DIR
from backend.app.rag.corpus import load_corpus
from backend.app.rag.search import HandbookSearch
from backend.app.services.copilot import ask
from backend.app.services.models import select
from backend.app.services.procedures import ProcedureError
from backend.app.services.scope import check_scope
from backend.app.simulation.scenario import load_scenarios
from experiments.evidence.evaluate import CONFIGURATIONS, load_questions
from experiments.local_inference.common import ROOT
from experiments.retrieval import embeddings

VARIANTS = {name + suffix: dataclasses.replace(configuration, procedures=not suffix)
            for name, configuration in CONFIGURATIONS.items() for suffix in ("", "R")
            if name + suffix != "C0R"}


class Remembering:
    """Gives the earlier result, with its time, if the same model gets the same request again."""

    def __init__(self, client: LlamaCppClient, results: dict[str, GenerationResult]) -> None:
        self.client, self.results = client, results

    def for_adapter(self, name: str | None) -> Remembering:
        return Remembering(self.client.for_adapter(name), self.results)

    def generate(self, messages, settings, schema=None, timeout=None) -> GenerationResult:
        request = json.dumps([self.client.adapter, [dataclasses.astuple(m) for m in messages],
                              schema, settings.max_tokens])
        key = hashlib.sha256(request.encode()).hexdigest()
        if key not in self.results:
            self.results[key] = self.client.generate(messages, settings, schema, timeout)
        return self.results[key]


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--save", type=Path, required=True)
    parser.add_argument("--set", choices=["heldout", "final"], default="final")
    parser.add_argument("--only", nargs="+", choices=list(VARIANTS), default=list(VARIANTS))
    parser.add_argument("--first", type=int, help="only the first questions, for a trial")
    arguments = parser.parse_args()
    settings = load_settings()
    server = LlamaCppClient(settings.inference_port, settings.context_size, model=settings.model)
    client = Remembering(server, {})
    questions = load_questions(arguments.set)[:arguments.first]
    scenarios = load_scenarios(SCENARIO_DIR)
    corpus = load_corpus(ROOT / "data" / "indexes" / "phak_ch8.json")
    rows = json.loads(arguments.save.read_text("utf-8")) if arguments.save.exists() else []
    done = {row["id"] for row in rows}  # saved after each question, so a run can be continued
    with embeddings.server():
        embeddings.load_vectors(corpus)
        hybrid = HandbookSearch(corpus, embeddings.EMBEDDER, EMBEDDING_INDEX, required=True)
        bm25 = HandbookSearch(corpus)
        for item in questions:
            if item["id"] in done:
                continue
            check_scope(item["question"])  # none of them is stopped by the operational safeguard
            for model in ("E3", "E8"):
                chosen = select(client, settings.model, model)
                for name in arguments.only:
                    row = {"id": item["id"], "configuration": name, "model": model}
                    started = time.perf_counter()
                    try:
                        answer = ask(item["question"], scenarios[item["scenario"]],
                                     item["position"], VARIANTS[name],
                                     bm25 if name == "C0" else hybrid, settings.passage_limit,
                                     chosen.client, settings.generation())
                    except ProcedureError:
                        rows.append({**row, "answer": None, "finish": "procedure", "passages": [],
                                     "total_s": round(time.perf_counter() - started, 4)})
                        continue
                    check = answer.assessment
                    rows.append({
                        **row, "answer": answer.generation.text,
                        "finish": answer.generation.finish_reason,
                        "route": answer.route and answer.route.value,
                        "passages": [s.result.passage.id for s in answer.sources],
                        "cited": [s.label for s in answer.sources if s.cited],
                        "notices": [dataclasses.asdict(n) for n in answer.notices],
                        "support": check and check.support.value,
                        "check_s": check.time_s if check else 0.0,
                        "generation_s": answer.generation.total_time,
                        "prompt_tokens": answer.generation.prompt_tokens,
                        "output_tokens": answer.generation.output_tokens,
                        "readings": answer.messages[-1].content.split("Reference passage")[0]
                        if answer.messages else None,
                    })
            arguments.save.write_text(json.dumps(rows, indent=1) + "\n", "utf-8", newline="\n")
            print(item["id"], f"{len(client.results)} requests", flush=True)


if __name__ == "__main__":
    main()
