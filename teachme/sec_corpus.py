"""Build chapter-addressable TeachMe collections from the 2027 SEC G3 corpus."""

import argparse
import json
import re
from html.parser import HTMLParser
from pathlib import Path
from typing import TypedDict
from urllib.parse import urlsplit

import numpy as np
import pymupdf
from sentence_transformers import SentenceTransformer

from teachme.chunking import chunk_text
from teachme.embeddings import MODEL_NAME
from teachme.postgres_store import (
    DIMENSIONS,
    ChapterPassage,
    import_collection,
    initialize,
    refresh_starter_passages,
)


class Subject(TypedDict):
    name: str
    code: str
    previous: str
    first: int
    last: int
    count: int
    syllabus: str
    notes_url: str
    notes: dict[str, list[str]]
    chapter_titles: dict[str, str]


MATH_TOPIC = re.compile(r"^([ANGCS]\d)\s*\n((?:[^\n]+\n){1,4}?)(?=\s*\u2022)", re.M)
SCIENCE_TOPIC = re.compile(
    r"^(\d{1,2})\.[ \t\n]+([^\n][\s\S]{0,150}?)\n[ \t\n]*(?:Content|Learning Outcomes)\s*\n",
    re.M,
)
DETAILS = re.compile(r'<details\b[^>]*\bid="([^"]+)"[^>]*>(.*?)</details>', re.S)


class NoteText(HTMLParser):
    """Extract the text of a revision accordion."""

    def __init__(self) -> None:
        super().__init__()
        self.parts: list[str] = []

    def handle_starttag(self, tag: str, attrs: list[tuple[str, str | None]]) -> None:
        if tag in {"p", "li", "h2", "h3", "td", "th", "br"}:
            self.parts.append("\n")

    def handle_data(self, data: str) -> None:
        self.parts.append(data)


def syllabus_passages(
    path: Path, subject: Subject
) -> tuple[dict[str, str], list[ChapterPassage]]:
    """Split the official subject-content pages at topic boundaries."""
    pattern = MATH_TOPIC if subject["code"] in {"K310", "K341"} else SCIENCE_TOPIC
    titles: dict[str, str] = {}
    passages: list[ChapterPassage] = []
    current = ""

    with pymupdf.open(path) as pdf:
        for number in range(subject["first"], subject["last"] + 1):
            text = pdf[number - 1].get_text()
            body = "\n".join(text.splitlines()[2:])
            cursor = 0
            for match in pattern.finditer(body):
                preceding = body[cursor : match.start()]
                if pattern is SCIENCE_TOPIC:
                    preceding = re.split(
                        r"(?m)^\s*SECTION [IVX]+:", preceding, maxsplit=1
                    )[0]
                add_segment(passages, path.name, number, current, preceding)
                current = match[1].zfill(2) if match[1].isdigit() else match[1]
                if current in titles:
                    raise ValueError(
                        f"Duplicate syllabus topic {current} in {path.name}."
                    )
                titles[current] = " ".join(match[2].split())
                cursor = match.start()
            add_segment(passages, path.name, number, current, body[cursor:])

    if len(titles) != subject["count"]:
        raise ValueError(
            f"{path.name}: expected {subject['count']} topics, found {list(titles)}."
        )
    return titles, passages


def add_segment(
    passages: list[ChapterPassage],
    source: str,
    page: int | None,
    chapter: str,
    text: str,
) -> None:
    if chapter and text.strip():
        passages.append(
            {"source": source, "page": page, "chapter": chapter, "text": text}
        )


def revision_passages(
    path: Path, subject: Subject, titles: dict[str, str]
) -> list[ChapterPassage]:
    details = dict(DETAILS.findall(path.read_text(encoding="utf-8")))
    passages: list[ChapterPassage] = []
    for section, chapters in subject["notes"].items():
        parser = NoteText()
        parser.feed(details[section])
        content = "".join(parser.parts)
        if len(content.split()) < 40:
            raise ValueError(f"Expected a revision chapter at {path.name}#{section}.")
        for chapter in chapters:
            if chapter not in titles:
                raise ValueError(f"Unknown chapter {chapter} in {path.name}.")
            add_segment(
                passages, f"{subject['notes_url']}#{section}", None, chapter, content
            )
    return passages


def starter_passages(subject: Subject, notes: dict[str, str], titles: dict[str, str]) -> list[ChapterPassage]:
    passages: list[ChapterPassage] = []
    for chapter, text in notes.items():
        if chapter not in titles:
            raise ValueError(f"Unknown starter-notes chapter {subject['code']} {chapter}.")
        source = f"TeachMe starter notes ({subject['code']} {chapter})"
        for paragraph in text.split("\n\n"):
            add_segment(passages, source, None, chapter, paragraph)
    return passages


def chapter_chunks(passages: list[ChapterPassage], titles: dict[str, str]) -> list[ChapterPassage]:
    return [
        {**passage, "text": f"{titles[passage['chapter']]}\n{text}"}
        for passage in passages
        for text in chunk_text(passage["text"], chunk_size=75, overlap=12)
    ]


def main() -> None:
    parser = argparse.ArgumentParser(description="Index TeachMe's bundled SEC G3 starter notes.")
    parser.add_argument(
        "directory", type=Path, help="Folder containing the SEC G3 source files"
    )
    action = parser.add_mutually_exclusive_group()
    action.add_argument(
        "--inspect", action="store_true", help="Show chapter coverage without indexing"
    )
    action.add_argument(
        "--refresh-starter-notes", action="store_true", help="Refresh only managed starter notes in existing collections"
    )
    action.add_argument(
        "--include-local-sources", action="store_true",
        help="Also index the mapped PDF and HTML files you supplied and have permission to use",
    )
    args = parser.parse_args()

    manifest: dict[str, Subject] = json.loads(
        (args.directory / "curriculum.json").read_text(encoding="utf-8-sig")
    )
    extra = json.loads(
        (args.directory / "starter-notes.json").read_text(encoding="utf-8")
    )
    if not args.inspect:
        initialize()
    model = None if args.inspect else SentenceTransformer(MODEL_NAME)
    for key, subject in manifest.items():
        titles = subject["chapter_titles"]
        passages = starter_passages(subject, extra.get(key, {}), titles)
        if args.include_local_sources:
            filename = Path(urlsplit(subject["syllabus"]).path).name
            titles, official = syllabus_passages(args.directory / filename, subject)
            revision = revision_passages(args.directory / f"o-level-{key}.html", subject, titles)
            coverage = {passage["chapter"] for passage in [*revision, *passages]}
            if coverage != titles.keys():
                raise ValueError(f"{key} is missing revision content for {titles.keys() - coverage}.")
            passages = [*official, *revision, *passages]

        covered_chapters = {passage["chapter"] for passage in passages}
        print(
            f"{subject['code']} {subject['name']} ({len(covered_chapters)}/{len(titles)} chapters with notes)",
            flush=True,
        )
        if args.inspect:
            for code, title in titles.items():
                availability = "" if code in covered_chapters else " (no bundled notes)"
                print(f"  {code} {title}{availability}")
            continue

        chunks = chapter_chunks(passages, titles)
        if not chunks and not args.refresh_starter_notes:
            continue
        assert model is not None
        vectors = model.encode(
            [chunk["text"] for chunk in chunks],
            normalize_embeddings=True,
            show_progress_bar=False,
        ) if chunks else np.empty((0, DIMENSIONS), dtype=np.float32)
        collection = f"sec-2027-{key}"
        if args.refresh_starter_notes:
            count = refresh_starter_passages(
                collection, MODEL_NAME, f"TeachMe starter notes ({subject['code']} ", chunks, vectors,
            )
        else:
            count = import_collection(collection, MODEL_NAME, chunks, vectors)
        print(f"  Indexed {count} chunks.", flush=True)


if __name__ == "__main__":
    main()
