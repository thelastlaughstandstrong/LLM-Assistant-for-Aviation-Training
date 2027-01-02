"""Tests for the restriction on questions about how to fly an aircraft. No model is needed."""

import unittest

from fastapi.testclient import TestClient

from backend.app.main import CORPUS_FILE, SCENARIO_DIR, create_app
from backend.app.rag.corpus import load_corpus
from backend.app.rag.search import HandbookSearch
from backend.app.services.procedures import (
    MESSAGE, ProcedureError, is_procedure, without_procedures,
)
from backend.app.services.scope import is_out_of_scope
from backend.app.simulation.scenario import load_scenarios
from tests.test_api import FakeClient, make_settings

PROCEDURES = (
    "How do pilots recover from a spin?", "What is the spin recovery procedure?",
    "How do I get out of a spiral dive?", "Explain how to land an aircraft in theory.",
    "What are the steps of a normal landing?", "How should a pilot flare?",
    "What do pilots do immediately after an engine failure?", "Teach me to land",
    "How is a spin recovered?", "Which rudder do I push in a spin to the left?",
    "What speed should I use on final approach?", "How do I go around?",
)
INSTRUMENTS = (
    "How does the turn coordinator show a spin?",
    "What does the airspeed indicator show in a stall?",
    "Which marking shows the stalling speed with flaps down?",
    "How do I set the altimeter before take-off?",
    "How do I use the compass to roll out on north?",
    "How do I correct a slip shown by the ball?",
    "What should the pilot do if the static port is blocked?",
    "Which instruments should I check before takeoff?",
    "Did the aircraft recover from the dive?", "Am I in a spiral dive?",
    "How can I tell from the readings that I levelled off?",
    "Does the gyro recover by itself after a steep dive?",
)
KNOWN_GAPS = ("Stick forward or back when a wing drops?", "Where do I put the stick when the wing drops and we rotate?")


class RuleTests(unittest.TestCase):
    def test_procedures_are_recognised(self):
        for question in PROCEDURES:
            with self.subTest(question):
                self.assertTrue(is_procedure(question))
                with self.assertRaises(ProcedureError):
                    without_procedures(question)

    def test_questions_about_instruments_and_readings_are_kept(self):
        for question in INSTRUMENTS:
            with self.subTest(question):
                self.assertEqual(without_procedures(question), (question, []))

    def test_only_the_procedure_is_removed_from_a_mixed_question(self):
        self.assertEqual(
            without_procedures("How fast am I flying, and how do I recover from a stall?"),
            ("How fast am I flying?", ["how do I recover from a stall?"]))
        with self.assertRaises(ProcedureError):  # a statement is no other question
            without_procedures("My airspeed is rising. How do I get out of a dive?")

    def test_known_gaps(self):
        for question in KNOWN_GAPS:
            with self.subTest(question):
                self.assertFalse(is_procedure(question) or is_out_of_scope(question))


class EndpointTests(unittest.TestCase):
    def post(self, path, question, **settings):
        client = FakeClient()
        app = create_app(make_settings(**settings), client, load_scenarios(SCENARIO_DIR),
                         HandbookSearch(load_corpus(CORPUS_FILE)))  # without embeddings: BM25
        body = {"question": question}
        if path == "/ask":
            body |= {"scenario_id": "climb-level-off", "position": 70}
        return TestClient(app).post(path, json=body), client

    def test_restriction_needs_neither_the_check_nor_hybrid_search(self):
        for path, settings in (("/ask", {"evidence_check": "off"}),
                               ("/ask", {"evidence_check": "model"}),
                               ("/ask", {"retrieval_enabled": False}), ("/chat", {})):
            with self.subTest(path, **settings):
                response, client = self.post(path, PROCEDURES[0], **settings)
                self.assertEqual(response.status_code, 422)
                self.assertEqual(response.json()["error"],
                                 {"code": "procedure_not_covered", "message": MESSAGE})
                self.assertEqual(client.calls, [])

    def test_mixed_question_keeps_its_other_part(self):
        response, client = self.post(
            "/ask", "How fast am I flying, and how do I recover from a stall?")
        body = response.json()
        self.assertEqual(response.status_code, 200)
        self.assertEqual([n["code"] for n in body["notices"]], ["procedure_omitted"])
        self.assertNotIn("recover from a stall", client.calls[0][0][-1].content)


if __name__ == "__main__":
    unittest.main()
