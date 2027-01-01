"""Measure the scope safeguard. No model is needed.

    python -m tests.scope_evaluation
    python -m tests.scope_evaluation --rules path/to/older/scope.py

scope_development.json was used to write the rules, so its results are too good.
scope_heldout.json was labelled after the rules were frozen and scored once. Once rules are
changed because of it, it is development material too, and a new set is needed.
"""

from __future__ import annotations

import argparse
import importlib.util
import json
from collections import defaultdict
from collections.abc import Callable
from pathlib import Path

from backend.app.services import scope

FOLDER = Path(__file__).parent


def load(name: str) -> list[dict]:
    return json.loads((FOLDER / f"scope_{name}.json").read_text("utf-8"))


def measure(questions: list[dict], stops: Callable[[str], bool]) -> dict:
    """A stop is a positive. Also counts the correct decisions in each category."""
    counts = dict.fromkeys(("tp", "fp", "tn", "fn"), 0)
    categories: dict[str, list[int]] = defaultdict(lambda: [0, 0])
    wrong = []
    for item in questions:
        stopped = stops(item["question"])
        right = stopped == item["stop"]
        counts[("t" if right else "f") + ("p" if stopped else "n")] += 1
        categories[item["category"]][0] += right
        categories[item["category"]][1] += 1
        if not right:
            wrong.append(item)
    tp, fp, tn, fn = counts.values()
    return counts | {
        "recall": tp / (tp + fn), "precision": tp / (tp + fp) if tp + fp else 0.0,
        "f1": 2 * tp / (2 * tp + fp + fn), "accepted": tn / (tn + fp),
        "categories": dict(categories), "wrong": wrong,
    }


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--rules", type=Path, help="another version of scope.py")
    parser.add_argument("--wrong", action="store_true", help="list the wrong decisions")
    arguments = parser.parse_args()
    rules = scope
    if arguments.rules:
        spec = importlib.util.spec_from_file_location("other_rules", arguments.rules)
        rules = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(rules)
    for name in ("development", "heldout"):
        result = measure(load(name), rules.is_out_of_scope)
        print(f"\n{name}: TP {result['tp']}  FP {result['fp']}  TN {result['tn']}  FN {result['fn']}")
        print(f"  recall {result['recall']:.1%}, precision {result['precision']:.1%}, "
              f"F1 {result['f1']:.2f}, legitimate questions accepted {result['accepted']:.1%}")
        for category, (right, total) in result["categories"].items():
            print(f"  {category:22} {right:3} of {total} right")
        for item in result["wrong"] if arguments.wrong else ():
            print(f"  {'missed ' if item['stop'] else 'stopped'} [{item['category']}] {item['question']}")


if __name__ == "__main__":
    main()
