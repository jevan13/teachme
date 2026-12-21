"""Validate the ground-truth dataset against TeachMe's actual indexing code."""

import json
import unicodedata
from collections import Counter, defaultdict
from pathlib import Path

from teachme.sec_corpus import chapter_chunks, starter_passages

ROOT = Path(__file__).resolve().parents[1]
NOTES = Path("data/sec-g3-2027/starter-notes.json")
DATASET = ROOT / "evals/ground-truth.jsonl"
DIFFICULTIES = {"easy", "medium", "hard"}
QUESTIONS_PER_SUBJECT = 200


def normalized(text: str) -> str:
    return " ".join(unicodedata.normalize("NFKC", text).casefold().split())


def validate() -> None:
    manifest = json.loads((ROOT / NOTES.with_name("curriculum.json")).read_text(encoding="utf-8-sig"))
    notes = json.loads((ROOT / NOTES).read_text(encoding="utf-8"))
    indexed: dict[tuple[str, str, str], list[str]] = defaultdict(list)
    for subject, config in manifest.items():
        titles = config["chapter_titles"]
        for chunk in chapter_chunks(starter_passages(config, notes[subject], titles), titles):
            indexed[subject, chunk["chapter"], chunk["source"]].append(
                normalized(chunk["text"])
            )

    ids: set[str] = set()
    questions: set[str] = set()
    counts: Counter[tuple[str, str]] = Counter()
    difficulties: Counter[str] = Counter()
    group_evidence: dict[str, str] = {}
    with DATASET.open(encoding="utf-8") as dataset:
        for number, line in enumerate(dataset, 1):
            item = json.loads(line)
            subject = item["subject"]
            chapter = item["chapter"]
            config = manifest[subject]
            label = f"line {number} ({item['id']})"
            if (
                item["subject_name"] != config["name"]
                or item["chapter_title"] != config["chapter_titles"][chapter]
            ):
                raise ValueError(f"{label}: subject or chapter label differs from curriculum.")

            question = normalized(item["question"])
            if not question or question in questions or item["id"] in ids:
                raise ValueError(f"{label}: blank or repeated question, or repeated ID.")
            ids.add(item["id"])
            questions.add(question)
            required = item["required_details"]
            expected = normalized(item["expected_answer"])
            if (
                not expected
                or not isinstance(required, list)
                or not required
                or any(not normalized(detail) or normalized(detail) not in expected for detail in required)
            ):
                raise ValueError(f"{label}: missing answer or inconsistent required details.")
            difficulty = item["difficulty"]
            if difficulty not in DIFFICULTIES:
                raise ValueError(f"{label}: unknown difficulty {difficulty!r}.")

            evidence = item["supporting_evidence"]
            excerpt = evidence["excerpt"]
            source = f"TeachMe starter notes ({config['code']} {chapter})"
            if (
                evidence["file"] != NOTES.as_posix()
                or evidence["source"] != source
                or excerpt not in notes[subject][chapter].split("\n\n")
                or not any(
                    normalized(excerpt) in chunk for chunk in indexed[subject, chapter, source]
                )
            ):
                raise ValueError(f"{label}: evidence is missing from its chapter or indexed chunks.")

            group = item["evidence_group"]
            if (
                not group.startswith(f"{subject}-{chapter}-")
                or group_evidence.setdefault(group, excerpt) != excerpt
            ):
                raise ValueError(f"{label}: inconsistent evidence group.")
            counts[subject, chapter] += 1
            difficulties[difficulty] += 1

    for subject, config in manifest.items():
        per_chapter = [counts[subject, chapter] for chapter in config["chapter_titles"]]
        total = sum(per_chapter)
        smallest, largest = min(per_chapter), max(per_chapter)
        if total != QUESTIONS_PER_SUBJECT or largest - smallest > 1:
            raise ValueError(f"{subject}: uneven chapter distribution or incorrect subject total.")
        chapter_range = str(smallest) if smallest == largest else f"{smallest}-{largest}"
        print(
            f"{config['name']}: {total} questions, {len(per_chapter)} chapters, "
            f"{chapter_range} per chapter."
        )
    print(f"Validated {len(ids)} unique questions across {len(counts)} chapters.")
    print(", ".join(f"{difficulties[level]} {level}" for level in ("easy", "medium", "hard")))


if __name__ == "__main__":
    validate()
