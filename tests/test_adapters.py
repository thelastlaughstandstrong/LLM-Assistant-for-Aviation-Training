"""Tests for finding an adapter and checking that it fits the model. They need no model."""

import hashlib
import json
import tempfile
import unittest
from pathlib import Path

from backend.app.llm.adapters import AdapterError, adapter_alias, find_adapter


class AdapterTest(unittest.TestCase):
    def setUp(self):
        temporary = tempfile.TemporaryDirectory()
        self.addCleanup(temporary.cleanup)
        self.folder = Path(temporary.name)
        (self.folder / "pilot").mkdir()
        self.file = self.folder / "pilot/adapter.gguf"
        self.file.write_bytes(b"adapter")
        self.record = {"config": {"base_model": {"id": "Qwen/Qwen3-4B"}},
                       "files": {"adapter.gguf": hashlib.sha256(b"adapter").hexdigest()}}
        self.write()

    def write(self):
        (self.folder / "pilot/run.json").write_text(json.dumps(self.record), "utf-8")

    def test_finds_an_adapter_for_the_right_model(self):
        self.assertEqual(find_adapter(self.folder, "pilot", "Qwen/Qwen3-4B"), self.file)
        self.assertEqual(adapter_alias("qwen3-4b-q4", "pilot"), "qwen3-4b-q4+pilot")

    def test_rejects_another_model_a_changed_file_and_paths(self):
        with self.assertRaisesRegex(AdapterError, "was trained for"):
            find_adapter(self.folder, "pilot", "microsoft/Phi-4-mini-instruct")
        for name in ("../pilot", "a/b", "", "missing"):
            with self.assertRaises(AdapterError):
                find_adapter(self.folder, name, "Qwen/Qwen3-4B")
        self.file.write_bytes(b"other")
        with self.assertRaisesRegex(AdapterError, "not the file"):
            find_adapter(self.folder, "pilot", "Qwen/Qwen3-4B")

    def test_rejects_an_unreadable_record(self):
        self.record = {}
        self.write()
        with self.assertRaisesRegex(AdapterError, "not a valid record"):
            find_adapter(self.folder, "pilot", "Qwen/Qwen3-4B")


if __name__ == "__main__":
    unittest.main()
