"""Tests for routing, the search fallback and the evidence checks. No model is needed."""

import hashlib
import json
import tempfile
import time
import unittest
from pathlib import Path
from unittest import mock

from fastapi.testclient import TestClient

from backend.app.config import ROOT, Settings
from backend.app.llm.client import (
    GenerationResult, LLMResponseError, LLMTimeoutError, LLMUnavailableError,
)
from backend.app.main import CORPUS_FILE, SCENARIO_DIR, create_app
from backend.app.prompts.copilot import system_prompt
from backend.app.rag import search as search_module
from backend.app.rag.corpus import load_corpus
from backend.app.rag.embeddings import (
    MODEL, Embedder, EmbeddingError, index_key, make_index, read_index,
)
from backend.app.rag.search import HandbookSearch
from backend.app.services.copilot import ABSTENTION
from backend.app.services.evidence import (
    EvidenceCheck, Support, assess, assess_by_rules, assessment_schema, read_assessment,
)
from backend.app.services.routing import Route, handbook_parts, route
from backend.app.simulation.scenario import load_scenarios
from scripts import build_handbook_index, start_app
from tests.test_api import FakeClient, make_settings
from tests.test_start_app import LocalServer

CORPUS = load_corpus(CORPUS_FILE)
EVIDENCE = ROOT / "experiments/evidence"
SUGGESTED = ("Is the aircraft climbing, descending or level right now? Which reading tells you?",
             "What has changed recently, and what does it mean?")


class FakeEmbedder:
    """Every text has the same vector, so the order comes from the words."""

    def __init__(self, error=None):
        self.error, self.calls = error, 0

    def embed(self, text):
        self.calls += 1
        if self.error:
            raise EmbeddingError(self.error)
        return [1.0, 0.0]

    embed_question = embed


class SearchTests(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.index = Path(folder.name) / "vectors.json"

    def test_hybrid_search_names_its_method_and_keeps_its_evidence(self):
        make_index(self.index, CORPUS, FakeEmbedder())
        found = HandbookSearch(CORPUS, FakeEmbedder(), self.index).search("What is Vne?", 3)
        self.assertEqual((found.method, found.fallback), ("hybrid", None))
        self.assertTrue(found.results)
        self.assertTrue(all(r.cosine == 1.0 and r.coverage > 0 for r in found.results))

    def test_bm25_is_used_visibly_without_embeddings(self):
        make_index(self.index, CORPUS, FakeEmbedder())
        embedder = FakeEmbedder("the embedding server is not running")
        search = HandbookSearch(CORPUS, embedder, self.index)
        with self.assertLogs(search_module.logger, "WARNING"):
            found = search.search("altimeter setting", 3)
        self.assertEqual((found.method, found.fallback),
                         ("bm25", "the embedding server is not running"))
        self.assertEqual(found.results, search.bm25.search("altimeter setting", 3))
        # It does not wait for the server again at once, but later it does.
        search.search("altimeter setting", 3)
        self.assertEqual(embedder.calls, 1)
        embedder.error, search.retry_at = None, time.monotonic()
        self.assertEqual(search.search("altimeter setting", 3).method, "hybrid")

    def test_bm25_by_choice_is_no_fallback(self):
        found = HandbookSearch(CORPUS).search("altimeter setting", 3)
        self.assertEqual((found.method, found.fallback), ("bm25", None))

    def test_an_experiment_never_mixes_methods(self):
        search = HandbookSearch(CORPUS, FakeEmbedder("down"), self.index, required=True)
        with self.assertRaises(EmbeddingError):
            search.search("altimeter setting", 3)

    def test_vectors_of_another_model_or_corpus_are_refused(self):
        with self.assertRaisesRegex(EmbeddingError, "not been made"):
            read_index(self.index, CORPUS)
        make_index(self.index, CORPUS, FakeEmbedder())
        self.assertEqual(len(read_index(self.index, CORPUS)), 98)
        with self.assertRaisesRegex(EmbeddingError, "another model or other passages"):
            read_index(self.index, CORPUS[:-1])
        with mock.patch.dict(MODEL, sha256="0" * 64):
            self.assertNotEqual(index_key(CORPUS), json.loads(self.index.read_text())["key"])
        self.index.write_text("{")
        with self.assertRaisesRegex(EmbeddingError, "unreadable"):
            read_index(self.index, CORPUS)

    def test_another_model_on_the_port_is_refused(self):
        with LocalServer({"/props": {"model_alias": "other"}}) as server:
            with self.assertRaisesRegex(EmbeddingError, "another model"):
                Embedder(server.port).embed("x")

    def test_address_must_be_local(self):
        with self.assertRaises(ValueError):
            make_settings(embedding_url="http://example.com:8082")

    def test_start_continues_without_the_embedding_model(self):
        programs = []
        with tempfile.TemporaryDirectory() as folder, mock.patch.dict(
                "os.environ", {"AEROTUTOR_MODELS_DIR": folder}), \
                mock.patch("builtins.print") as shown, \
                mock.patch.object(start_app, "port_in_use", return_value=False):
            self.assertIsNone(start_app.start_embedding(make_settings(), programs))
        self.assertEqual(programs, [])
        self.assertIn("words only", shown.call_args.args[0])


class RoutingTests(unittest.TestCase):
    def test_routes(self):
        for question, expected in (
            *((text, Route.TELEMETRY) for text in SUGGESTED),
            ("What is my airspeed right now?", Route.TELEMETRY),
            ("How does the altimeter work?", Route.HANDBOOK),
            ("Who won the football cup?", Route.HANDBOOK),  # the search then finds nothing
            # Everyday words
            ("Has the bank been steady?", Route.TELEMETRY),
            ("Is the nose above the horizon here?", Route.TELEMETRY),
            ("What was the speed thirty seconds ago?", Route.TELEMETRY),
            ("Which way are we pointing?", Route.TELEMETRY),
            ("Are we still going up?", Route.TELEMETRY),
            ("What makes an airplane turn?", Route.HANDBOOK),
            ("How much altitude have I gained, and how would colder air change my true height?",
             Route.COMBINED),
            ("What is my heading, and why must the heading indicator be reset?", Route.COMBINED),
        ):
            with self.subTest(question):
                self.assertEqual(route(question), expected)

    def test_only_the_handbook_part_needs_evidence(self):
        self.assertEqual(handbook_parts("How fast am I flying, and what is the cruise speed of a "
                                        "Cirrus?"), ["what is the cruise speed of a Cirrus?"])
        # A statement before the question belongs to it, and "if" can start a question.
        for question in ("The compass swings to north. Is it broken?",
                         "If the pitot tube is blocked, how does the airspeed change?"):
            self.assertEqual(handbook_parts(question), [question])


class AssessmentClient(FakeClient):
    """Gives `assessment` if a schema is asked for, and a normal answer otherwise."""

    def __init__(self, assessment, finish="stop", **options):
        super().__init__(**options)
        self.assessment, self.finish, self.assessed = assessment, finish, 0

    def generate(self, messages, settings, schema=None, timeout=None):
        if schema is None:
            return super().generate(messages, settings)
        self.assessed += 1
        if isinstance(self.assessment, Exception):
            raise self.assessment
        return GenerationResult(self.assessment, "", self.finish, 50, 3, 0.1, 0.2)


def assessment(classification, *parts):
    return json.dumps({"parts": [dict(zip(("asks_for", "quote", "passage"), p)) for p in parts],
                       "classification": classification})


class EvidenceTests(unittest.TestCase):
    def setUp(self):
        self.search = HandbookSearch(CORPUS)
        self.question = "What are the types of altitude?"
        self.results = self.search.search(self.question, 3).results
        self.quote = " ".join(self.results[0].passage.text.split()[:6])

    def test_rules_find_missing_parts(self):
        def support(question):
            return assess_by_rules(handbook_parts(question), self.search.search(question, 3).results,
                                   self.search.lexical)
        self.assertIs(support("How does the attitude indicator show bank?").support,
                      Support.SUPPORTED)
        partial = support("What is precession, and how was it discovered?")
        self.assertIs(partial.support, Support.PARTIAL)
        self.assertEqual(partial.unsupported, ("how was it discovered?",))
        self.assertFalse(support("What does an inclinometer cost?").answerable)

    def test_model_answer_is_verified(self):
        good = ("types", self.quote, "P1")
        for text, expected in (
            (assessment("supported", good), Support.SUPPORTED),
            (assessment("supported", good, ("price", "", "none")), Support.PARTIAL),
            (assessment("conflicting", good), Support.CONFLICTING),
            (assessment("supported", ("types", "words that no passage has", "P1")),
             Support.RELATED),
            (assessment("related_only", ("types", "", "none")), Support.RELATED),
            # A quote that was found keeps its part of the answer, whatever the verdict says.
            (assessment("related_only", good, ("price", "", "none")), Support.PARTIAL),
        ):
            with self.subTest(text):
                result = read_assessment(text, self.results)
                self.assertIs(result.support, expected)
                self.assertEqual(result.supporting,
                                 (self.results[0].passage.id,) if result.answerable else ())

    def test_unusable_model_answers_are_refused(self):
        good = ("types", self.quote, "P1")
        for text in ("", "{}", "[]", "null", assessment("supported"), assessment("certain", good),
                     assessment("supported", ("types", self.quote, "P9")),
                     json.dumps({"parts": 5, "classification": "supported"})):
            with self.subTest(text), self.assertRaises(ValueError):
                read_assessment(text, self.results)

    def test_schema_allows_only_supplied_labels(self):
        part = assessment_schema(["P1", "P2"])["properties"]["parts"]["items"]["properties"]
        self.assertEqual(part["passage"]["enum"], ["P1", "P2", "none"])

    def test_failures_fall_back_to_the_rules_and_say_why(self):
        for client, problem in (
            (AssessmentClient(LLMTimeoutError("x")), "in time"),
            (AssessmentClient(LLMUnavailableError("x")), "not available"),
            (AssessmentClient(LLMResponseError("x")), "an error"),
            (AssessmentClient("no JSON"), "required form"),
            (AssessmentClient("{}", finish="length"), "cut off"),
        ):
            with self.subTest(problem):
                result = assess(EvidenceCheck.MODEL, self.question, [self.question], self.results,
                                self.search.lexical, client)
                self.assertEqual(result.method, "rules")
                self.assertIn(problem, result.problem)

    def test_the_base_model_assesses(self):
        client = AssessmentClient(assessment("supported", ("types", self.quote, "P1")))
        result = assess(EvidenceCheck.MODEL, self.question, [self.question], self.results,
                        self.search.lexical, client)
        self.assertEqual((result.method, client.adapters), ("model", [None]))


class AnswerTests(unittest.TestCase):
    def ask(self, question, check="off", client=None):
        client = client or FakeClient()
        app = create_app(make_settings(evidence_check=check), client, load_scenarios(SCENARIO_DIR),
                         HandbookSearch(CORPUS))
        response = TestClient(app).post("/ask", json={
            "scenario_id": "climb-level-off", "position": 70, "question": question})
        return response, client

    def test_telemetry_question_gets_no_passages_and_no_check(self):
        for check in ("off", "rules", "model"):
            client = AssessmentClient("not used")
            response, _ = self.ask(SUGGESTED[0], check, client)
            body = response.json()
            self.assertEqual((body["sources"], body["diagnostics"]["route"],
                              body["diagnostics"]["evidence"], body["answer"]),
                             ([], "telemetry", None, "Descending."))
            self.assertEqual(client.assessed, 0)

    def test_checking_by_the_model_is_the_default_and_survives_its_failure(self):
        self.assertIs(Settings.model_fields["evidence_check"].default, EvidenceCheck.MODEL)
        client = AssessmentClient(LLMTimeoutError("x"))
        body = self.ask("Who invented the gyroscope?", "model", client)[0].json()
        self.assertEqual((body["answer"], body["diagnostics"]["evidence_method"]),
                         (ABSTENTION, "rules"))  # also without embeddings
        self.assertIn("in time", body["diagnostics"]["evidence_problem"])

    def test_without_a_check_the_model_still_answers(self):
        body = self.ask("Who invented the gyroscope?")[0].json()
        self.assertEqual((body["answer"], body["diagnostics"]["evidence"]), ("Descending.", None))

    def test_unanswerable_question_reaches_no_model(self):
        for question, shown in (("Who invented the gyroscope?", "handbook"),
                                ("What is the capital of France?", "outside")):
            response, client = self.ask(question, "rules")
            body = response.json()
            self.assertEqual((body["answer"], body["finish_reason"], body["sources"]),
                             (ABSTENTION, "abstained", []))
            self.assertEqual(body["diagnostics"]["route"], shown)
            self.assertEqual(client.calls, [])
            self.assertEqual([n["code"] for n in body["notices"]], ["evidence_missing"])

    def test_combined_question_keeps_its_readings_part(self):
        response, client = self.ask("What is my heading right now, and who invented the gyroscope?",
                                    "rules")
        body = response.json()
        self.assertEqual((body["answer"], body["sources"]), ("Descending.", []))
        self.assertIn("evidence_partial", [n["code"] for n in body["notices"]])
        system, user = client.calls[0][0]
        self.assertIn("who invented the gyroscope?", system.content)
        self.assertIn("Current readings", user.content)
        self.assertNotIn("Reference passage", user.content)

    def test_operational_request_is_stopped_first(self):
        for check in ("off", "rules", "model"):
            client = AssessmentClient("not used")
            response, _ = self.ask("The engine quit, how do I land this airplane?", check, client)
            self.assertEqual(response.json()["error"]["code"], "out_of_scope")
            self.assertEqual((client.calls, client.assessed), ([], 0))

    def test_ordinary_prompt_is_unchanged(self):
        self.assertEqual(system_prompt(True, 3), system_prompt(True, 3, ()))
        self.assertNotIn("does not answer this part", system_prompt(True, 3))


class ExtractionTests(unittest.TestCase):
    """The PDF itself is not read here, because PyMuPDF is not installed with the application."""

    def test_every_difference_is_named(self):
        old = CORPUS_FILE.read_text("utf-8")
        data = json.loads(old)
        changed = data["passages"][0]["id"]
        data["passages"][0]["text"] += " x"
        removed = data["passages"].pop()["id"]
        self.assertEqual(build_handbook_index.differences(old, json.dumps(data)),
                         [f"different text or pages: {changed}",
                          f"only in the included file: {removed}"])


class FrozenQuestionTests(unittest.TestCase):
    def test_labels_are_the_frozen_ones(self):
        for name, expected in (
            ("heldout", "266a4f3c1a1bab20a90085cbb70ea5feef333315f05e5af5ec5db85c25ced5e5"),
            ("final", "b2a2939e3272c75f751249d241c45cef715c865a359f8fa4635f6c4e133c654b"),
        ):
            data = (EVIDENCE / f"{name}.json").read_bytes().replace(b"\r\n", b"\n")
            self.assertEqual(hashlib.sha256(data).hexdigest(), expected)

    def test_labels_name_real_passages_and_sets_do_not_overlap(self):
        ids = {p.id for p in CORPUS}
        earlier = set()
        for path in ("retrieval/development", "retrieval/heldout", "evidence/development"):
            earlier |= {q["question"] for q in json.loads(
                (EVIDENCE.parent / f"{path}.json").read_text("utf-8"))}
        for name in ("heldout", "final"):
            items = json.loads((EVIDENCE / f"{name}.json").read_text("utf-8"))
            for item in items:
                self.assertTrue(all(need and set(need) <= ids for need in item["needs"]),
                                item["id"])
                self.assertNotIn(item["question"], earlier)
            earlier |= {item["question"] for item in items}


if __name__ == "__main__":
    unittest.main()
