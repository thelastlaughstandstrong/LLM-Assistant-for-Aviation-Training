"""Tests for the prompt of the /chat route. They need no model."""

import unittest

from backend.app.prompts.tutor import build_messages, system_prompt, user_message


class PromptTests(unittest.TestCase):
    def test_no_label_is_mentioned_without_passages(self):
        for message in build_messages("Climbing?", "Altitude: 3000 ft"):
            self.assertNotRegex(message.content, r"P\d")
        self.assertIn("do not cite", system_prompt(0))

    def test_only_supplied_labels_are_allowed(self):
        prompt = system_prompt(2)
        self.assertIn("[P1], [P2]", prompt)
        self.assertNotIn("[P3]", prompt)

    def test_passages_are_labelled_in_order(self):
        text = user_message("Why?", None, ["First.", "Second."])
        self.assertEqual(text, "Reference passages\n[P1] First.\n\n[P2] Second.\n\nQuestion: Why?")


if __name__ == "__main__":
    unittest.main()
