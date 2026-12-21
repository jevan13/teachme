"""Compare retrieval configurations on isolated copies of the public starter notes."""

import json
import re
import sqlite3
from collections.abc import Sequence
from contextlib import closing
from dataclasses import dataclass
from itertools import pairwise
from statistics import fmean
from time import perf_counter

import numpy as np

from evals.scoring import EvaluationCase
from evals.validate import ROOT
from teachme.benchmark import normalize_text
from teachme.chunking import chunk_text
from teachme.embeddings import MODEL_NAME
from teachme.postgres_store import fuse_rankings, reranking_model, retrieval_model
from teachme.query_rewriting import local_search_query
from teachme.reranking import RERANK_CANDIDATES
from teachme.sec_corpus import starter_passages

ALTERNATE_MODEL = "sentence-transformers/paraphrase-MiniLM-L3-v2"
CORPUS = ROOT / "data/sec-g3-2027"
BASE_SIZE = 75
BASE_OVERLAP = 12
EVIDENCE_THRESHOLD = 0.8
WORD = re.compile(r"\w+")


def build_chunks(size: int, overlap: int) -> list[dict]:
    manifest = json.loads((CORPUS / "curriculum.json").read_text(encoding="utf-8-sig"))
    notes = json.loads((CORPUS / "starter-notes.json").read_text(encoding="utf-8"))
    chunks = []
    for subject, config in manifest.items():
        titles = config["chapter_titles"]
        for passage in starter_passages(config, notes[subject], titles):
            for text in chunk_text(passage["text"], size, overlap):
                chunks.append({
                    **passage, "collection": f"sec-2027-{subject}", "position": len(chunks),
                    "text": f"{titles[passage['chapter']]}\n{text}",
                })
    return chunks


@dataclass
class LocalIndex:
    chunks: list[dict]
    vectors: np.ndarray
    model: str

    @classmethod
    def build(cls, size: int, overlap: int, model: str) -> "LocalIndex":
        chunks = build_chunks(size, overlap)
        vectors = retrieval_model(model).encode(
            [chunk["text"] for chunk in chunks], normalize_embeddings=True, show_progress_bar=False,
        )
        return cls(chunks, vectors, model)

    def rank(self, scores: np.ndarray, top_k: int, collection: str | None = None, chapter: str | None = None) -> list[dict]:
        order = np.argsort(-scores, kind="stable")
        return [
            {**self.chunks[index], "score": float(scores[index])}
            for index in order
            if (collection is None or self.chunks[index]["collection"] == collection)
            and (chapter is None or self.chunks[index]["chapter"] == chapter)
        ][:top_k]

    def search(
        self, question: str, top_k: int, *, search_query: str | None = None,
        collection: str | None = None, chapter: str | None = None,
    ) -> list[dict]:
        vector = retrieval_model(self.model).encode(
            [search_query or question], normalize_embeddings=True, show_progress_bar=False,
        )[0]
        return self.rank(self.vectors @ vector, top_k, collection, chapter)


def evidence_coverage(case: EvaluationCase, hits: Sequence[dict]) -> float:
    """Measure which adjacent reference words survive across the retrieved windows."""
    gold = list(pairwise(WORD.findall(normalize_text(case.supporting_evidence.excerpt))))
    retrieved = {
        gram for hit in hits if hit["source"] == case.supporting_evidence.source
        for gram in pairwise(WORD.findall(normalize_text(hit["text"])))
    }
    return sum(gram in retrieved for gram in gold) / len(gold) if gold else 0.0


def measurements(cases: Sequence[EvaluationCase], hits: Sequence[list[dict]]) -> dict:
    rows = []
    for case, ranked in zip(cases, hits, strict=True):
        at_3 = evidence_coverage(case, ranked[:3])
        at_5 = evidence_coverage(case, ranked[:5])
        rows.append({
            "id": case.id, "hit_at_3": at_3 >= EVIDENCE_THRESHOLD, "hit_at_5": at_5 >= EVIDENCE_THRESHOLD,
            "evidence_coverage_at_5": at_5,
        })
    return {
        "n": len(rows),
        **{metric: fmean(row[metric] for row in rows) for metric in (
            "hit_at_3", "hit_at_5", "evidence_coverage_at_5",
        )},
        "rows": rows,
    }


def lexical_index(db: sqlite3.Connection, chunks: list[dict]) -> None:
    db.execute("CREATE VIRTUAL TABLE passages USING fts5(text, tokenize='porter unicode61')")
    db.executemany("INSERT INTO passages(rowid, text) VALUES (?, ?)", (
        (chunk["position"], chunk["text"]) for chunk in chunks
    ))


def lexical_hits(db: sqlite3.Connection, chunks: list[dict], query: str) -> list[dict]:
    terms = list(dict.fromkeys(WORD.findall(query.casefold())))
    if not terms:
        return []
    expression = " OR ".join(f'"{term}"' for term in terms)
    rows = db.execute(
        "SELECT rowid, bm25(passages) FROM passages WHERE passages MATCH ? ORDER BY 2, 1 LIMIT ?",
        (expression, RERANK_CANDIDATES),
    )
    return [{**chunks[index], "score": -score} for index, score in rows]


def run_retrieval(cases: list[EvaluationCase], rerank_limit: int) -> dict:
    queries = [local_search_query(case.question) for case in cases]
    embeddings: dict[str, np.ndarray] = {}
    results: dict[str, dict] = {}
    errors: dict[str, str] = {}
    for size, overlap, model in (
        (75, 12, MODEL_NAME), (35, 8, MODEL_NAME), (55, 10, MODEL_NAME), (75, 12, ALTERNATE_MODEL),
    ):
        profile = f"{size}/{overlap} | {model.split('/')[-1]} | semantic"
        print(f"Retrieval: {profile}", flush=True)
        try:
            index = LocalIndex.build(size, overlap, model)
            if model not in embeddings:
                embeddings[model] = retrieval_model(model).encode(
                    queries, normalize_embeddings=True, show_progress_bar=False,
                )
        except (OSError, RuntimeError, ValueError) as error:
            errors[profile] = type(error).__name__
            continue
        started = perf_counter()
        scores = embeddings[model] @ index.vectors.T
        semantic = [index.rank(row, RERANK_CANDIDATES) for row in scores]
        results[profile] = measurements(cases, semantic) | {
            "chunks": len(index.chunks), "seconds": round(perf_counter() - started, 3),
        }
        if (size, overlap, model) != (BASE_SIZE, BASE_OVERLAP, MODEL_NAME):
            continue
        started = perf_counter()
        with closing(sqlite3.connect(":memory:")) as db:
            lexical_index(db, index.chunks)
            hybrid = [
                fuse_rankings(hits, lexical_hits(db, index.chunks, query), RERANK_CANDIDATES)
                for hits, query in zip(semantic, queries, strict=True)
            ]
        results["75/12 | all-MiniLM-L6-v2 | hybrid (SQLite)"] = measurements(cases, hybrid) | {
            "chunks": len(index.chunks), "seconds": round(perf_counter() - started, 3),
        }
        sample = sorted(range(len(cases)), key=lambda i: (i * 104729) % len(cases))[:rerank_limit]
        sampled = [cases[i] for i in sample]
        rankings = [hybrid[i] for i in sample]
        results["75/12 | hybrid | matched rerank sample"] = measurements(sampled, rankings)
        try:
            pairs = [(case.question, hit["text"]) for case, hits in zip(sampled, rankings, strict=True) for hit in hits]
            started = perf_counter()
            predicted = iter(reranking_model().predict(pairs, show_progress_bar=False))
            reranked = [
                sorted(hits, key=lambda hit: float(next(predicted)), reverse=True)
                for hits in rankings
            ]
            results["75/12 | hybrid + MiniLM cross-encoder | matched sample"] = measurements(sampled, reranked) | {
                "seconds": round(perf_counter() - started, 3),
            }
        except (OSError, RuntimeError, ValueError) as error:
            errors["cross-encoder reranking"] = type(error).__name__
    return {"profiles": results, "errors": errors}
