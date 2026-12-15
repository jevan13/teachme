"""Search TeachMe embedding payloads with an in-memory FAISS index."""

import argparse
import json
from collections.abc import Sequence
from pathlib import Path
from typing import TypedDict

import faiss
import numpy as np
from sentence_transformers import SentenceTransformer

from teachme.embeddings import EmbeddedChunk, read_embeddings
from teachme.pdf_ingestion import PDFPage

DEFAULT_TOP_K = 3


class SearchHit(TypedDict):
    source: str
    page: int | None
    text: str
    score: float


def build_index(chunks: Sequence[EmbeddedChunk]) -> faiss.IndexFlatIP:
    """Add normalized chunk embeddings to an exact cosine similarity index."""
    vectors = np.asarray([chunk["embedding"] for chunk in chunks], dtype=np.float32)
    if vectors.ndim != 2 or not vectors.shape[1]:
        raise ValueError("An index requires at least one non-empty chunk embedding.")
    if not np.isfinite(vectors).all():
        raise ValueError("Chunk embeddings must contain only finite numbers.")
    index = faiss.IndexFlatIP(vectors.shape[1])
    index.add(vectors)
    return index


def search_chunks(
    chunks: Sequence[EmbeddedChunk],
    question: str,
    model: SentenceTransformer,
    top_k: int = DEFAULT_TOP_K,
) -> list[SearchHit]:
    """Build an in-memory index and return the highest-scoring chunks."""
    index = build_index(chunks) if chunks else None
    return search_index(index, chunks, question, model, top_k)


def search_index(
    index: faiss.IndexFlatIP | None,
    chunks: Sequence[PDFPage],
    question: str,
    model: SentenceTransformer,
    top_k: int = DEFAULT_TOP_K,
) -> list[SearchHit]:
    """Search an existing index and resolve its rows to citations."""
    if top_k < 1:
        raise ValueError("Top-k must be at least 1.")
    if not question.strip():
        raise ValueError("The question must contain text.")
    if index is None:
        return []
    if index.ntotal != len(chunks):
        raise ValueError("The index and chunk metadata have different row counts.")

    if not chunks:
        return []

    query = model.encode([question], normalize_embeddings=True, show_progress_bar=False)
    if query.shape[1] != index.d:
        raise ValueError("The query and index have different embedding dimensions.")
    if not np.isfinite(query).all():
        raise ValueError("The query embedding must contain only finite numbers.")
    scores, rows = index.search(query, min(top_k, len(chunks)))

    hits: list[SearchHit] = []
    for score, row in zip(scores[0], rows[0], strict=True):
        chunk = chunks[row]
        hits.append(
            {
                "score": float(score),
                "source": chunk["source"],
                "page": chunk["page"],
                "text": chunk["text"],
            }
        )
    return hits


def main() -> None:
    parser = argparse.ArgumentParser(
        description="Search a TeachMe embeddings JSON file."
    )
    parser.add_argument("embeddings", type=Path, help="Path to an embeddings JSON file")
    parser.add_argument("question", help="Question to search for")
    parser.add_argument(
        "--top-k", type=int, default=DEFAULT_TOP_K, help="Maximum number of matches"
    )
    args = parser.parse_args()

    try:
        payload = read_embeddings(args.embeddings)
        model = SentenceTransformer(payload["model"])
        hits = search_chunks(payload["chunks"], args.question, model, args.top_k)
    except (OSError, ValueError, RuntimeError, TypeError, KeyError) as error:
        parser.exit(1, f"Could not search embeddings: {error}\n")

    print(json.dumps(hits, indent=2))


if __name__ == "__main__":
    main()
