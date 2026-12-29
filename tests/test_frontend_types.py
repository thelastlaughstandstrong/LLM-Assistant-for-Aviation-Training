"""The page's TypeScript types must match the backend's schemas. Node.js is not needed."""

import re
import unittest
from types import NoneType
from typing import get_args

from backend.app.config import ROOT
from backend.app.schemas import chat, simulation

SOURCE = ROOT / "frontend/src"


class FrontendTypeTests(unittest.TestCase):
    def test_fields_and_optional_values_match(self):
        text = (SOURCE / "types.ts").read_text(encoding="utf-8")
        interfaces = re.findall(r"export interface (\w+) \{\n(.*?)\n\}", text, re.DOTALL)
        self.assertGreater(len(interfaces), 10)
        for name, body in interfaces:
            with self.subTest(name):
                model = getattr(simulation, name, None) or getattr(chat, name)
                fields = dict(re.findall(r"^  (\w+): (.+);$", body, re.MULTILINE))
                self.assertEqual(set(fields), set(model.model_fields))
                for field, kind in fields.items():
                    optional = NoneType in get_args(model.model_fields[field].annotation)
                    self.assertEqual(kind.endswith("| null"), optional, field)

    def test_answers_are_never_inserted_as_html(self):
        for file in SOURCE.rglob("*.ts*"):
            self.assertNotRegex(file.read_text(encoding="utf-8"), "innerHTML|InnerHTML", file.name)


if __name__ == "__main__":
    unittest.main()
