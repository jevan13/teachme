"""Benchmark TeachMe's PostgreSQL retrieval against labelled passages."""

import argparse
import json
from collections.abc import Sequence
from pathlib import Path
from typing import Annotated, TypedDict
from unicodedata import normalize

from pydantic import BaseModel, Field, PositiveInt, StringConstraints, TypeAdapter

from teachme.postgres_store import PostgresRetriever, database
from teachme.vector_search import DEFAULT_TOP_K, SearchHit
from teachme.vector_store import SEARCH_MODES

DEFAULT_DATASET = Path("data/sec-g3-2027/retrieval-benchmark.json")
PROFILES = (*SEARCH_MODES, "hybrid-rerank")
NonEmptyText = Annotated[str, StringConstraints(strip_whitespace=True, min_length=1)]


def normalize_text(text: str) -> str:
    """Compare labelled excerpts independently of casing and whitespace."""
    return " ".join(normalize("NFKC", text).casefold().split())


class RelevantPassage(BaseModel):
    source: NonEmptyText
    page: PositiveInt | None
    contains: NonEmptyText

    def matches(self, source: str, page: int | None, text: str) -> bool:
        return (
            source == self.source
            and page == self.page
            and normalize_text(self.contains) in normalize_text(text)
        )


class BenchmarkQuestion(BaseModel):
    id: NonEmptyText
    collection: NonEmptyText
    question: NonEmptyText
    relevant: Annotated[list[RelevantPassage], Field(min_length=1)]


class QuestionResult(TypedDict):
    id: str
    first_relevant_rank: int | None
    retrieved_count: int


class ProfileResult(TypedDict):
    profile: str
    hit_at_1: float
    hit_at_k: float
    mrr_at_k: float
    questions: list[QuestionResult]


def load_questions(path: Path) -> list[BenchmarkQuestion]:
    questions = TypeAdapter(list[BenchmarkQuestion]).validate_json(
        path.read_text(encoding="utf-8-sig")
    )
    if not questions or len({question.id for question in questions}) != len(questions):
        raise ValueError("The benchmark requires questions with unique IDs.")
    return questions


def validate_labels(questions: Sequence[BenchmarkQuestion]) -> None:
    """Fail early when the active corpus no longer contains a gold excerpt."""
    collections = sorted({question.collection for question in questions})
    with database() as connection:
        rows = connection.execute(
            """
            SELECT collection, source, page, text
            FROM teachme_chunks WHERE collection = ANY(%s)
            """,
            (collections,),
        ).fetchall()

    by_collection: dict[str, list[tuple[str, int | None, str]]] = {
        collection: [] for collection in collections
    }
    for collection, source, page, text in rows:
        by_collection[collection].append((source, page, text))

    for question in questions:
        for label in question.relevant:
            if not any(
                label.matches(*row) for row in by_collection[question.collection]
            ):
                raise ValueError(
                    f"{question.id}: labelled excerpt is missing from "
                    f"{question.collection!r} ({label.source}, page {label.page})."
                )


def first_relevant_rank(
    hits: Sequence[SearchHit], labels: Sequence[RelevantPassage], top_k: int
) -> int | None:
    for rank, hit in enumerate(hits[:top_k], start=1):
        if any(
            label.matches(hit["source"], hit["page"], hit["text"]) for label in labels
        ):
            return rank
    return None


def benchmark(
    questions: Sequence[BenchmarkQuestion], profile: str, top_k: int
) -> ProfileResult:
    rerank = profile == "hybrid-rerank"
    mode = "hybrid" if rerank else profile
    retrievers: dict[str, PostgresRetriever] = {}
    details: list[QuestionResult] = []
    for question in questions:
        if question.collection not in retrievers:
            retrievers[question.collection] = PostgresRetriever(
                question.collection, mode=mode, rerank=rerank
            )
        hits = retrievers[question.collection].search(question.question, top_k)
        details.append(
            {
                "id": question.id,
                "first_relevant_rank": first_relevant_rank(
                    hits, question.relevant, top_k
                ),
                "retrieved_count": len(hits),
            }
        )

    ranks = [row["first_relevant_rank"] for row in details]
    matched = [rank for rank in ranks if rank is not None]
    return {
        "profile": profile,
        "hit_at_1": ranks.count(1) / len(ranks),
        "hit_at_k": len(matched) / len(ranks),
        "mrr_at_k": sum(1 / rank for rank in matched) / len(ranks),
        "questions": details,
    }


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--dataset", type=Path, default=DEFAULT_DATASET)
    parser.add_argument("--top-k", type=int, default=DEFAULT_TOP_K)
    parser.add_argument(
        "--profile", action="append", choices=PROFILES, help="Repeat to select profiles"
    )
    parser.add_argument(
        "--json", action="store_true", help="Include per-question results as JSON"
    )
    args = parser.parse_args()
    if args.top_k < 1:
        parser.error("--top-k must be at least 1.")

    try:
        questions = load_questions(args.dataset)
        validate_labels(questions)
        results = [
            benchmark(questions, profile, args.top_k)
            for profile in dict.fromkeys(args.profile or PROFILES)
        ]
    except (OSError, ValueError, RuntimeError, TypeError, KeyError) as error:
        parser.exit(1, f"Retrieval benchmark failed: {error}\n")

    if args.json:
        report = {"question_count": len(questions), "top_k": args.top_k, "profiles": results}
        print(json.dumps(report, indent=2))
        return

    print(f"{len(questions)} labelled questions | top-k = {args.top_k}")
    print(f"{'Profile':<16} {'Hit@1':>8} {f'Hit@{args.top_k}':>8} {f'MRR@{args.top_k}':>8}")
    for result in results:
        print(
            f"{result['profile']:<16} {result['hit_at_1']:>8.1%} "
            f"{result['hit_at_k']:>8.1%} {result['mrr_at_k']:>8.3f}"
        )
        misses = [q["id"] for q in result["questions"] if q["first_relevant_rank"] is None]
        if misses:
            print("  Misses:", ", ".join(misses))


if __name__ == "__main__":
    main()
