"""Tests for the retrieval experiment. They need no model."""

import hashlib
import json
import unittest

from backend.app.config import ROOT
from backend.app.rag.bm25 import BM25Retriever
from backend.app.rag.corpus import load_corpus
from experiments.retrieval.evaluate import found_share, load_questions, measure
from experiments.retrieval.methods import (
    Existing, Hybrid, Lexical, Semantic, handbook_names,
)

PASSAGES = load_corpus(ROOT / "data" / "indexes" / "phak_ch8.json")
IDS = [passage.id for passage in PASSAGES]


def unit(position: int) -> list[float]:
    return [float(i == position) for i in range(len(PASSAGES))]


class QuestionTests(unittest.TestCase):
    def test_labels_name_existing_passages(self):
        questions = load_questions("development") + load_questions("heldout")
        self.assertEqual(len({q["id"] for q in questions}), len(questions))
        for q in questions:
            with self.subTest(q["id"]):
                self.assertLessEqual({i for need in q["needs"] for i in need}, set(IDS))
                no_answer = q["category"] in ("outside", "insufficient", "telemetry_only")
                self.assertEqual(not q["needs"], no_answer)

    def test_the_two_sets_share_no_question(self):
        sets = [{q["question"].lower() for q in load_questions(name)}
                for name in ("development", "heldout")]
        self.assertFalse(sets[0] & sets[1])

    def test_held_out_questions_stay_frozen(self):
        content = json.dumps(load_questions("heldout"), sort_keys=True).encode()
        self.assertEqual(hashlib.sha256(content).hexdigest(), "7e9bc0d27b0e3772bc9e84363b1c282d09abbb3f6a5ef3eb24fada735241c9ed")


class MethodTests(unittest.TestCase):
    def test_r0_is_the_applications_search(self):
        retriever, application = Existing(PASSAGES), BM25Retriever(PASSAGES)
        for q in load_questions("development"):
            expected = [r.passage.id for r in application.search(q["question"], 3)]
            self.assertEqual(retriever.search(q["question"]), expected)

    def test_names_are_written_the_handbooks_way(self):
        self.assertEqual(handbook_names("What is Vne?"), "what is never exceed speed ?")
        self.assertEqual(handbook_names("the directional-gyro"), "the heading indicator")
        self.assertEqual(handbook_names("canvas and casino"), "canvas and casino")

    def test_lexical_search_knows_other_names(self):
        found = Lexical(PASSAGES).search("What does the directional gyro depend on?")
        self.assertIn("gyroscopic-flight-instruments-heading-indicator-1", found)

    def test_semantic_search_returns_nothing_below_the_limit(self):
        vectors = [unit(i) for i in range(len(PASSAGES))]
        query = [0.6, 0.8] + [0.0] * (len(PASSAGES) - 2)
        retriever = Semantic(PASSAGES, vectors, lambda _: query, min_cosine=0.7)
        self.assertEqual(retriever.search("x"), [IDS[1]])
        retriever.min_cosine = 0.9
        self.assertEqual(retriever.search("x"), [])

    def test_fusion_prefers_what_both_lists_rank_high(self):
        class Fixed:
            def __init__(self, order):
                self.values = {i: 1 - n / 10 for n, i in enumerate(order)}

            def scores(self, _):
                return [(self.values.get(i, 0.0), i in self.values) for i in range(len(PASSAGES))]

        semantic = Fixed([2, 1, 3])
        semantic.passages = PASSAGES
        hybrid = Hybrid(Fixed([0, 1]), semantic, gate="either")
        self.assertEqual(hybrid.search("x", 1), [IDS[1]])
        hybrid.gate = "both"
        self.assertEqual(hybrid.search("x"), [IDS[1]])


class MeasureTests(unittest.TestCase):
    def test_recall_counts_each_needed_thing(self):
        item = {"needs": [["a", "b"], ["c"]]}
        self.assertEqual(found_share(item, ["a", "b"]), 0.5)
        self.assertEqual(found_share(item, ["c", "b"]), 1.0)

    def test_an_empty_result_is_a_rejection(self):
        rows = measure(Existing(PASSAGES), [
            {"id": "1", "category": "outside", "question": "Who won the football world cup?",
             "needs": []}])
        self.assertTrue(rows[0]["rejected"])


if __name__ == "__main__":
    unittest.main()
