"""Extract the passages of the handbook search again, and compare them with the included file.

    pip install -r requirements-data.txt       better in a separate environment
    python -m scripts.build_handbook_index

Downloads Chapter 8 of the FAA handbook if it is not present and checks its hash. By default,
nothing is overwritten: the script only says whether data/indexes/phak_ch8.json is the same.
With pymupdf 2.3, it is the same byte for byte. Another version could read the PDF differently.
"""

from __future__ import annotations

import argparse
import json
import re
from collections import Counter
from dataclasses import dataclass
from pathlib import Path

from backend.app.rag.corpus import CORPUS_VERSION
from scripts.setup_local_inference import fetch

ROOT = Path(__file__).resolve().parents[1]
PDF = ROOT / "data/raw/faa_phak/10_phak_ch8.pdf"
INCLUDED = ROOT / "data/indexes/phak_ch8.json"
URL = "https://www.faa.gov/sites/faa.gov/files/10_phak_ch8.pdf"
SHA256 = "9117a43d144ea04eec44fc456a6a8d00934fba5e7b4a34431150f82e62deef9b"
DOCUMENT = "Pilot's Handbook of Aeronautical Knowledge (FAA-H-8083-25C)"
CHAPTER = "Chapter 8: Flight Instruments"

MAX_WORDS = 230
MIN_WORDS = 40
FOOTER_HEIGHT = 45
COLUMN_WIDTH = 240  # distance from the left edge of the text to a point between the columns
ONE_WORD_HEADINGS = {"Introduction", "Altimeter", "Tachometer", "Inclinometer", "Precession"}


@dataclass
class Line:
    page: int
    kind: str  # "h1", "h2", "h3" or "body"
    text: str
    starts_paragraph: bool


def classify(font: str, size: float, text: str) -> str | None:
    """Text kind by font. None means a caption, figure label or page number."""
    size = round(size, 1)
    if font == "Helvetica-Bold" and size in (10.0, 12.0):
        if len(re.findall(r"[A-Za-z]{2,}", text)) < 2 and text not in ONE_WORD_HEADINGS:
            return None  # instrument markings inside figures
        return "h1" if size == 12.0 else "h2"
    if font == "Times-BoldItalic" and size == 11.0:
        return "h3"
    # Captions use 9-point Times-Italic. Page 8-19 sets its main text in another font.
    if (font.startswith("Times") and size >= 9.9) or (font == "TimesNewRomanPSMT" and size >= 9):
        return "body"
    return None


def read_lines(path: Path) -> list[Line]:
    """Lines of body text and headings in reading order."""
    import pymupdf  # only needed here, and not installed with the application

    lines: list[Line] = []
    with pymupdf.open(path) as document:
        for number, page in enumerate(document, start=1):
            left_edge = 72 if number % 2 else 36  # mirrored margins
            found = []
            for block_number, block in enumerate(page.get_text("dict")["blocks"]):
                for line in block.get("lines", []):
                    text = "".join(span["text"] for span in line["spans"]).strip()
                    if not text or line["bbox"][1] > page.rect.height - FOOTER_HEIGHT:
                        continue
                    main = max(line["spans"], key=lambda span: len(span["text"]))
                    kind = classify(main["font"], main["size"], text)
                    if kind is None:
                        continue
                    x, y = line["bbox"][0], line["bbox"][1]
                    column = int(x > left_edge + COLUMN_WIDTH)
                    found.append((column, round(y), x, block_number, kind, text))
            found.sort()
            previous = None
            for column, y, x, block, kind, text in found:
                # Lines at the same height in one column belong together.
                if previous and previous[:2] == (column, y) and lines[-1].kind == kind:
                    lines[-1].text += " " + text
                else:
                    gap = previous is None or previous[0] != column or y - previous[1] > 15
                    lines.append(Line(number, kind, text, gap))
                previous = (column, y)
    return lines


def clean(text: str) -> str:
    text = text.replace("\u00ba", "\u00b0").replace("\u00ad", "").replace("\ufb01", "fi")
    text = re.sub(r"\s+", " ", text)
    return re.sub(r"(\w)- (?=[a-z])", r"\1-", text).strip()


@dataclass
class Paragraph:
    headings: tuple[str, ...]
    first_page: int
    last_page: int
    text: str


def paragraphs(lines: list[Line]) -> list[Paragraph]:
    result: list[Paragraph] = []
    path: dict[str, str] = {}
    previous_kind = ""
    for line in lines:
        if line.kind != "body":
            text = clean(line.text)
            if previous_kind == line.kind:  # a heading that needs two lines
                path[line.kind] += " " + text
            else:
                path[line.kind] = text
                for lower in {"h1": ("h2", "h3"), "h2": ("h3",), "h3": ()}[line.kind]:
                    path.pop(lower, None)
        else:
            headings = tuple(path[kind] for kind in ("h1", "h2", "h3") if kind in path)
            last = result[-1] if result else None
            # A gap starts a new paragraph, unless the sentence is still running.
            running = last and not re.search(r"[.:?!\])]$", last.text)
            if last and last.headings == headings and (running or not line.starts_paragraph):
                last.text += " " + line.text
                last.last_page = line.page
            else:
                result.append(Paragraph(headings, line.page, line.page, line.text))
        previous_kind = line.kind
    for paragraph in result:
        paragraph.text = clean(paragraph.text)
    return result


def split_long(paragraph: Paragraph) -> list[Paragraph]:
    """Split a very long paragraph between sentences."""
    parts, current = [], ""
    for sentence in re.split(r"(?<=[.!?\]])\s+(?=[A-Z])", paragraph.text):
        if current and len(f"{current} {sentence}".split()) > MAX_WORDS:
            parts.append(current)
            current = sentence
        else:
            current = f"{current} {sentence}".strip()
    return [Paragraph(paragraph.headings, paragraph.first_page, paragraph.last_page, text)
            for text in (*parts, current)]


def build_passages(items: list[Paragraph]) -> list[dict]:
    """Join neighbouring paragraphs of one section, up to the length limit."""
    groups: list[list[Paragraph]] = []
    for item in (part for paragraph in items for part in split_long(paragraph)):
        words = len(item.text.split())
        if groups and groups[-1][0].headings == item.headings:
            total = sum(len(p.text.split()) for p in groups[-1])
            if total + words <= MAX_WORDS or words < MIN_WORDS:
                groups[-1].append(item)
                continue
        groups.append([item])
    counts: Counter[str] = Counter()
    passages = []
    for group in groups:
        section = " > ".join(group[0].headings)
        slug = re.sub(r"[^a-z0-9]+", "-", section.lower()).strip("-")
        counts[slug] += 1
        passages.append({
            "id": f"{slug}-{counts[slug]}",
            "section": section,
            "first_page": f"8-{group[0].first_page}",
            "last_page": f"8-{group[-1].last_page}",
            "text": "\n".join(p.text for p in group),
        })
    return passages


def corpus_text(pdf: Path) -> str:
    return json.dumps({
        "version": CORPUS_VERSION, "document": DOCUMENT, "chapter": CHAPTER,
        "source_url": URL, "source_sha256": SHA256,
        "settings": {"max_words": MAX_WORDS, "min_words": MIN_WORDS},
        "passages": build_passages(paragraphs(read_lines(pdf))),
    }, ensure_ascii=False, indent=1) + "\n"


def differences(old: str, new: str) -> list[str]:
    """Each passage that is not the same, and the first other field that differs."""
    before, after = json.loads(old), json.loads(new)
    found = [f"field {key!r}" for key in before.keys() | after.keys()
             if key != "passages" and before.get(key) != after.get(key)]
    first, second = ({p["id"]: p for p in data["passages"]} for data in (before, after))
    found += [f"only in the included file: {i}" for i in first.keys() - second.keys()]
    found += [f"only in the new extraction: {i}" for i in second.keys() - first.keys()]
    found += [f"different text or pages: {i}" for i in first.keys() & second.keys()
              if first[i] != second[i]]
    return sorted(found) or ["only the order or the formatting differs"]


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--pdf", type=Path, default=PDF, help="use this copy of the chapter")
    parser.add_argument("--output", type=Path,
                        help="also write the new extraction to this file, which must not exist")
    arguments = parser.parse_args()
    fetch(URL, arguments.pdf, SHA256)
    new = corpus_text(arguments.pdf)
    if arguments.output:
        with arguments.output.open("x", encoding="utf-8", newline="\n") as file:
            file.write(new)
    old = INCLUDED.read_bytes().decode("utf-8").replace("\r\n", "\n")
    if new == old:
        print(f"The same: {len(json.loads(new)['passages'])} passages, {len(new.encode())} bytes.")
        return
    raise SystemExit("The extraction differs from the included file:\n  "
                     + "\n  ".join(differences(old, new)))


if __name__ == "__main__":
    main()
