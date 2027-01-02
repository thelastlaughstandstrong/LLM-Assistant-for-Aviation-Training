"""Tests for handbook search, prompts, answer checks and the replay API. No model needed."""

import hashlib
import json
import tempfile
import unittest
from pathlib import Path
from unittest import mock

from fastapi.testclient import TestClient

from backend.app.llm.client import GenerationResult, LLMUnavailableError, PromptTooLongError
from backend.app.main import CORPUS_FILE, SCENARIO_DIR, create_app
from backend.app.rag.bm25 import BM25Retriever, stem, tokenise
from backend.app.rag.corpus import CorpusError, Passage, load_corpus
from backend.app.rag.search import HandbookSearch
from backend.app.services.copilot import CONFIGURATIONS, Configuration, ask
from backend.app.services.validation import check_answer, cited_labels, quantities
from backend.app.simulation.scenario import load_scenarios, parse_scenario
from tests.test_api import ApiTestCase, FakeClient, make_settings
from tests.test_simulation import climb


def passage(name, text, page="8-1"):
    return Passage(name, "Handbook", "Chapter 8", name, page, page, text)


PASSAGES = [
    passage("altimeter", "The altimeter measures height above a pressure level.", "8-3"),
    passage("lag", "The vertical speed indicator needs six to nine seconds to stabilise.", "8-8"),
    passage("compass", "The magnetic compass shows errors when turning.", "8-26"),
    passage("gyro", "A gyroscope keeps its position in space.", "8-15"),
]


class RetrievalTests(unittest.TestCase):
    def setUp(self):
        self.retriever = BM25Retriever(PASSAGES)

    def ids(self, question, limit=3):
        return [r.passage.id for r in self.retriever.search(question, limit)]

    def test_words_are_matched_across_endings_and_abbreviations(self):
        self.assertEqual({stem(w) for w in ("climb", "climbs", "climbing", "climbed")}, {"climb"})
        self.assertEqual(tokenise("What is the VSI?"), tokenise("vsi"))
        self.assertEqual(self.ids("Why is the VSI slow to stabilise?")[0], "lag")

    def test_ranking_limit_and_repeatability(self):
        self.assertEqual(self.ids("altimeter pressure level")[0], "altimeter")
        self.assertLessEqual(len(self.ids("indicator pressure compass gyroscope", 2)), 2)
        self.assertEqual(self.ids("magnetic compass"), self.ids("magnetic compass"))

    def test_unrelated_question_finds_nothing(self):
        for question in ("Who won the football cup?", "What is it?", ""):
            self.assertEqual(self.ids(question), [])

    def test_missing_or_broken_corpus(self):
        with self.assertRaises(CorpusError):
            load_corpus(SCENARIO_DIR / "missing.json")
        with self.assertRaises(CorpusError):
            load_corpus(next(SCENARIO_DIR.glob("*.json")))

    def test_index_is_the_evaluated_one(self):
        self.assertEqual(hashlib.sha256(CORPUS_FILE.read_bytes()).hexdigest(),
                         "fae7b94744ab71fd3d7d24fe337be16b45d58e8ee1ddef62dfda5c6aba427640")

    def test_real_handbook_pages(self):
        corpus = load_corpus(CORPUS_FILE)
        self.assertGreater(len(corpus), 80)
        for item in corpus:
            first, last = (int(p.removeprefix("8-")) for p in (item.first_page, item.last_page))
            self.assertTrue(1 <= first <= last <= 28 and last - first <= 1, item.id)
        retriever = BM25Retriever(corpus)
        for words, text, page in (  # found by hand in the PDF
            ("needle stabilizes after a short period lag", "6–9 seconds", "8-8"),
            ("standard-rate turn defined degrees per second", "3° per second", "8-17"),
            ("attitude indicator limits banking plane", "from 100° to 110°", "8-19"),
        ):
            found = [r.passage for r in retriever.search(words, 3) if text in r.passage.text]
            self.assertEqual([p.first_page for p in found], [page], words)


class ValidationTests(unittest.TestCase):
    def codes(self, answer, evidence="", passages=0):
        return [n.code for n in check_answer(answer, evidence, passages)]

    def test_citations(self):
        self.assertEqual(cited_labels("It lags [P2], see [P1, P2]."), ["P2", "P1"])
        self.assertEqual(self.codes("It lags [P2].", passages=2), [])
        for answer in ("It lags [P3].", "See [V1].", "See [P1, P4]."):
            self.assertEqual(self.codes(answer, passages=2), ["unknown_citation"], answer)
        self.assertEqual(self.codes("It lags [P1]."), ["unknown_citation"])

    def test_numbers(self):
        evidence = "Altitude: 4509 ft, vertical speed -480 ft/min, heading 005 deg, 30 s"
        self.assertEqual(self.codes("4,509 feet, descending at 480 fpm for 30 seconds, "
                                    "heading 5°.", evidence), [])
        self.assertEqual(self.codes("You are at 4600 ft.", evidence), ["number_not_in_evidence"])
        # The same number with another unit is not the same value.
        self.assertEqual(self.codes("You climbed 480 ft.", evidence), ["number_not_in_evidence"])
        self.assertEqual(quantities("500 ft/min"), [("ft/min", 500.0)])
        self.assertEqual(self.codes("There are 6 instruments.", evidence), [])


class LimitedClient(FakeClient):
    """Refuses prompts with more than `limit` passages, like a full context."""

    def __init__(self, limit):
        super().__init__()
        self.limit = limit

    def generate(self, messages, settings):
        count = messages[1].content.count("[P")
        if count > self.limit:
            raise PromptTooLongError(5000, 256, 4096)
        return super().generate(messages, settings)


class CopilotTests(unittest.TestCase):
    question = "Why does the vertical speed indicator lag behind the altimeter?"

    def run_ask(self, configuration, client=None, scenario=None, position=70):
        client = client or FakeClient()
        answer = ask(self.question, scenario or parse_scenario(climb()), position, configuration,
                     HandbookSearch(PASSAGES, bm25=BM25Retriever(PASSAGES, min_coverage=0.05)), 3, client, make_settings().generation())
        return answer, client.calls[-1][0]

    def test_each_configuration_sees_only_its_permitted_inputs(self):
        expected = {  # current readings, history and changes, passages
            "E0": (False, False, False), "E2": (True, True, False), "E3": (True, True, True),
            "E7": (True, True, True), "T1": (True, False, True)}
        for name, permitted in expected.items():
            _, (system, user) = self.run_ask(CONFIGURATIONS[name])
            seen = ("Current readings" in user.content,
                    "Earlier readings" in user.content or "Changes calculated" in user.content,
                    "Reference passage" in user.content)
            self.assertEqual(seen, permitted, name)
            self.assertEqual("may cite are" in system.content, permitted[2], name)
            self.assertEqual("No readings are supplied" in system.content, not permitted[0], name)
            self.assertTrue(user.content.endswith(f"Question: {self.question}"))
        self.assertEqual(CONFIGURATIONS["E3"], CONFIGURATIONS["E7"])  # only the adapter differs

    def test_events_and_notes_are_not_sent_to_the_model(self):
        scenario = load_scenarios(SCENARIO_DIR)["readings-disagree"]
        answer, messages = self.run_ask(Configuration(), scenario=scenario, position=80)
        self.assertTrue(answer.snapshot.events)
        self.assertIn("opposite direction", answer.reading_notes[0])
        sent = " ".join(m.content for m in messages).lower()
        for text in ("opposite", "events", "modified", "disagree", "captain"):
            self.assertNotIn(text, sent)

    def test_whole_passages_are_left_out_when_the_prompt_is_full(self):
        answer, messages = self.run_ask(Configuration(), LimitedClient(1))
        self.assertEqual((len(answer.sources), answer.omitted_passages), (1, 1))
        self.assertIn(answer.sources[0].result.passage.text, messages[1].content)
        self.assertIn("may cite are: [P1].", messages[0].content)
        with self.assertRaises(PromptTooLongError):
            self.run_ask(Configuration(), LimitedClient(-1))

    def test_sources_match_labels(self):
        answer, messages = self.run_ask(Configuration(), FakeClient(text="It lags [P1]."))
        self.assertEqual([s.label for s in answer.sources if s.cited], ["P1"])
        for source in answer.sources:
            self.assertIn(f"[{source.label}] ({source.result.passage.section}, "
                          f"{source.result.passage.pages})", messages[1].content)


class ReplayApiTests(ApiTestCase):
    def setUp(self):
        self.client = FakeClient(text="It rose by 100 ft [P9].")
        self.api = self.make_api(self.client)

    def make_api(self, client, **settings):
        app = create_app(make_settings(**settings), client, load_scenarios(SCENARIO_DIR),
                         HandbookSearch(PASSAGES))
        return TestClient(app, raise_server_exceptions=False)

    def ask(self, api=None, **changes):
        return (api or self.api).post("/ask", json={
            "scenario_id": "climb-level-off", "position": 70,
            "question": "Does the vertical speed indicator lag?", **changes})

    def test_built_page_is_served_and_a_missing_build_is_explained(self):
        with tempfile.TemporaryDirectory() as folder:
            dist = Path(folder) / "dist"
            app = create_app(make_settings(), FakeClient(), {}, HandbookSearch(PASSAGES), dist)
            api = TestClient(app)
            missing = api.get("/")
            self.assertEqual(missing.status_code, 503)
            self.assertIn("npm run build", missing.text)
            self.assertEqual(api.get("/scenarios").status_code, 200)
            # Built while the backend is running
            (dist / "assets").mkdir(parents=True)
            (dist / "index.html").write_text("<title>AeroTutor</title>", encoding="utf-8")
            (dist / "assets/index-1.js").write_text("1", encoding="utf-8")
            self.assertIn("AeroTutor", api.get("/").text)
            self.assertEqual(api.get("/assets/index-1.js").text, "1")
            self.assertEqual(api.get("/assets/missing.js").status_code, 404)
            self.assertEqual(api.post("/").status_code, 405)

    def test_scenarios_and_state(self):
        listed = self.api.get("/scenarios").json()
        self.assertEqual(len(listed["variables"]), 6)
        self.assertFalse([s for s in listed["scenarios"] if "heldout" in s["id"]])
        state = self.api.get("/scenarios/climb-level-off/state?position=70").json()
        self.assertEqual((state["position"], state["current"]["index"]), (70, 70))
        self.assertGreater(state["seconds_to_next"], 0)
        untimed = self.api.get("/scenarios/turn-through-north/state?position=70").json()
        self.assertIsNone(untimed["seconds_to_next"])
        self.assertIsNone(untimed["changes"][0]["elapsed_s"])

    def test_answer_uses_the_requested_moment(self):
        body = self.ask().json()
        self.assertEqual(body["snapshot"]["position"], 70)
        self.assertEqual(body["snapshot"],
                         self.api.get("/scenarios/climb-level-off/state?position=70").json())
        self.assertEqual(body["sources"][0]["pages"], "p. 8-8")
        self.assertEqual([n["code"] for n in body["notices"]],
                         ["unknown_citation", "number_not_in_evidence"])
        self.assertIn("Current readings at time", self.client.calls[0][0][1].content)

    def test_requests_are_independent(self):
        self.ask(question="First question about the altimeter")
        self.ask()
        self.assertNotIn("First question", str(self.client.calls[1][0]))

    def test_invalid_requests(self):
        self.assert_error(self.ask(scenario_id="missing"), 404, "not_found")
        self.assert_error(self.ask(scenario_id="../secret"), 422, "invalid_request")
        for changes in ({"position": 9999}, {"position": -1}, {"question": " "},
                        {"retrieval": False}, {"model": "x"}):
            self.assert_error(self.ask(**changes), 422, "invalid_request")
        self.assertEqual(self.client.calls, [])
        self.assert_error(self.api.get("/scenarios/climb-level-off/state?position=x"), 422,
                          "invalid_request")

    def test_model_failure(self):
        with self.assertLogs("backend.app", "WARNING"):
            self.assert_error(self.ask(self.make_api(FakeClient(LLMUnavailableError("down")))),
                              503, "inference_unavailable")

    def test_switches_come_from_settings(self):
        client = FakeClient()
        api = self.make_api(client, retrieval_enabled=False, telemetry_context="current")
        body = self.ask(api).json()
        self.assertEqual((body["sources"], body["retrieval_enabled"], body["telemetry_context"]),
                         ([], False, "current"))
        self.assertNotIn("Earlier readings", client.calls[0][0][1].content)

    def test_works_without_the_handbook(self):
        with mock.patch("backend.app.main.load_corpus", side_effect=CorpusError("none")), \
                self.assertLogs("backend.app", "WARNING"):
            app = create_app(make_settings(), FakeClient(), load_scenarios(SCENARIO_DIR))
        body = self.ask(TestClient(app)).json()
        self.assertEqual((body["sources"], body["retrieval_enabled"]), ([], False))

    def test_cut_answer_is_marked(self):
        client = FakeClient()
        client.generate = lambda *_: GenerationResult("It is", "", "length", 5, 2, 0.1, 0.2)
        body = self.ask(self.make_api(client)).json()
        self.assertEqual([n["code"] for n in body["notices"]], ["answer_cut"])
        self.assertTrue(json.dumps(body))


if __name__ == "__main__":
    unittest.main()
