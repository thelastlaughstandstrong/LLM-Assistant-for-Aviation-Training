"""Record the example comparisons that the page shows without a running model.

    python -m scripts.record_examples

Asks the running backend each question below twice: the base model with the question only
(/chat), and AeroTutor with the same base model (/ask, E3). Every answer is saved as it was
given, good or bad, to frontend/src/recorded.json. Build the frontend again afterwards.
"""

from __future__ import annotations

import json
from datetime import date
from typing import Any
from urllib.request import Request, urlopen

from backend.app.config import ROOT, load_settings

OUTPUT = ROOT / "frontend/src/recorded.json"
EXAMPLES = (
    ("heading-not-refreshed", 90, "Can I rely on the heading reading at this moment?"),
    ("climb-level-off", 70, "What does the vertical speed reading tell me about this climb?"),
    ("readings-disagree", 90, "Do the altitude and vertical speed readings agree, and what can "
                              "I conclude from them?"),
)


def call(url: str, body: dict[str, Any] | None = None) -> Any:
    data = None if body is None else json.dumps(body).encode()
    request = Request(url, data, {"Content-Type": "application/json"})
    with urlopen(request, timeout=180) as response:
        return json.load(response)


def main() -> None:
    settings = load_settings()
    backend = f"http://{settings.backend_host}:{settings.backend_port}"
    titles = {item["id"]: item["title"] for item in call(f"{backend}/scenarios")["scenarios"]}
    examples = []
    for scenario, position, question in EXAMPLES:
        print(f"Asking about {scenario} ...", flush=True)
        examples.append({
            "scenario_title": titles[scenario],
            "question": question,
            "vanilla": call(f"{backend}/chat", {"question": question}),
            "aerotutor": call(f"{backend}/ask", {"scenario_id": scenario, "position": position,
                                                  "question": question, "model": "E3"}),
        })
    record = {"recorded_on": date.today().isoformat(), "examples": examples}
    OUTPUT.write_text(json.dumps(record, indent=1, ensure_ascii=False) + "\n", "utf-8", newline="\n")
    print(f"Saved {OUTPUT.relative_to(ROOT)}")


if __name__ == "__main__":
    main()
