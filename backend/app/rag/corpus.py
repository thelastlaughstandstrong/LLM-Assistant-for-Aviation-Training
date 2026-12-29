"""Passages of reference documents, with the details needed to cite them."""

from __future__ import annotations

import json
from dataclasses import dataclass
from pathlib import Path

CORPUS_VERSION = 1


class CorpusError(ValueError):
    """The passage file is missing or unusable."""


@dataclass(frozen=True)
class Passage:
    id: str
    document: str
    chapter: str
    section: str
    first_page: str
    last_page: str
    text: str

    @property
    def pages(self) -> str:
        if self.first_page == self.last_page:
            return f"p. {self.first_page}"
        return f"pp. {self.first_page} to {self.last_page}"


def load_corpus(path: Path) -> list[Passage]:
    try:
        data = json.loads(Path(path).read_text("utf-8"))
        if data["version"] != CORPUS_VERSION:
            raise CorpusError(f"{path} has another format version. Restore it from the repository.")
        passages = [Passage(document=data["document"], chapter=data["chapter"], **item)
                    for item in data["passages"]]
    except FileNotFoundError as error:
        raise CorpusError(f"{path} does not exist.") from error
    except (KeyError, TypeError, json.JSONDecodeError) as error:
        raise CorpusError(f"{path} is not a valid passage file: {error!r}") from error
    if not passages or len({passage.id for passage in passages}) != len(passages):
        raise CorpusError(f"{path} has no passages, or repeated ids.")
    return passages
