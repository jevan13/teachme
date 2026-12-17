"""Build chapter-addressable TeachMe collections from the 2027 SEC G3 corpus."""

import argparse
import json
import re
from html.parser import HTMLParser
from pathlib import Path
from typing import TypedDict
from urllib.parse import urlsplit
from urllib.request import Request, urlopen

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


def download_source(url: str, path: Path) -> None:
    """Cache a missing public source for local indexing."""
    if path.exists():
        return
    request = Request(url, headers={"User-Agent": "Mozilla/5.0"})
    with urlopen(request, timeout=30) as response:
        content = response.read()
    if path.suffix == ".pdf" and not content.startswith(b"%PDF"):
        raise ValueError(f"Expected a PDF from {url}.")
    path.write_bytes(content)


def starter_passages(subject: Subject, notes: dict[str, str], titles: dict[str, str]) -> list[ChapterPassage]:
    passages: list[ChapterPassage] = []
    for chapter, text in notes.items():
        if chapter not in titles:
            raise ValueError(f"Unknown starter-notes chapter {subject['code']} {chapter}.")
        add_segment(passages, f"TeachMe starter notes ({subject['code']} {chapter})", None, chapter, text)
    return passages


def chapter_chunks(passages: list[ChapterPassage], titles: dict[str, str]) -> list[ChapterPassage]:
    return [
        {**passage, "text": f"{titles[passage['chapter']]}\n{text}"}
        for passage in passages
        for text in chunk_text(passage["text"], chunk_size=75, overlap=12)
    ]


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "directory", type=Path, help="Folder containing the SEC G3 source files"
    )
    action = parser.add_mutually_exclusive_group()
    action.add_argument(
        "--inspect", action="store_true", help="Show the validated topic map"
    )
    action.add_argument(
        "--refresh-starter-notes", action="store_true", help="Refresh only managed starter notes in existing collections"
    )
    parser.add_argument(
        "--download", action="store_true", help="Fetch any missing source files"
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
        if args.refresh_starter_notes:
            titles = subject["chapter_titles"]
            chunks = chapter_chunks(starter_passages(subject, extra.get(key, {}), titles), titles)
            vectors = model.encode(
                [chunk["text"] for chunk in chunks], normalize_embeddings=True, show_progress_bar=False,
            ) if chunks else np.empty((0, DIMENSIONS), dtype=np.float32)
            count = refresh_starter_passages(
                f"sec-2027-{key}", MODEL_NAME, f"TeachMe starter notes ({subject['code']} ", chunks, vectors,
            )
            print(f"{subject['code']} {subject['name']}: {count} starter-note chunks.", flush=True)
            continue
        filename = Path(urlsplit(subject["syllabus"]).path).name
        syllabus = args.directory / filename
        notes = args.directory / f"o-level-{key}.html"
        if args.download:
            download_source(subject["syllabus"], syllabus)
            download_source(subject["notes_url"], notes)
        titles, official = syllabus_passages(syllabus, subject)
        revision = revision_passages(notes, subject, titles)
        revision.extend(starter_passages(subject, extra.get(key, {}), titles))

        coverage = {passage["chapter"] for passage in revision}
        if coverage != titles.keys():
            raise ValueError(
                f"{key} is missing revision content for {titles.keys() - coverage}."
            )
        print(
            f"{subject['code']} {subject['name']} ({len(titles)} chapters)", flush=True
        )
        if args.inspect:
            for code, title in titles.items():
                print(f"  {code} {title}")
            continue

        chunks = chapter_chunks([*official, *revision], titles)
        vectors = model.encode(
            [chunk["text"] for chunk in chunks],
            normalize_embeddings=True,
            show_progress_bar=False,
        )
        count = import_collection(f"sec-2027-{key}", MODEL_NAME, chunks, vectors)
        print(f"  Indexed {count} chunks.", flush=True)


if __name__ == "__main__":
    main()
