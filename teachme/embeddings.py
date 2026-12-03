"""Generate local Sentence Transformers embeddings for PDF chunks."""

import argparse
import json
from collections.abc import Sequence
from pathlib import Path
from typing import TypedDict

import pymupdf
from sentence_transformers import SentenceTransformer

from teachme.chunking import DEFAULT_CHUNK_SIZE, DEFAULT_OVERLAP, chunk_pages
from teachme.pdf_ingestion import PDFPage, ingest_pdf

MODEL_NAME = "sentence-transformers/all-MiniLM-L6-v2"


class EmbeddedChunk(PDFPage):
    embedding: list[float]


class EmbeddingPayload(TypedDict):
    model: str
    chunks: list[EmbeddedChunk]


def read_embeddings(path: Path) -> EmbeddingPayload:
    """Read the JSON output, including files written by Windows PowerShell."""
    return json.loads(path.read_text(encoding="utf-8-sig"))


def embed_chunks(
    chunks: Sequence[PDFPage], model: SentenceTransformer
) -> list[EmbeddedChunk]:
    """Encode chunk text and keep the accompanying citation metadata."""
    if not chunks:
        return []

    vectors = model.encode(
        [chunk["text"] for chunk in chunks],
        normalize_embeddings=True,
        show_progress_bar=False,
    )
    return [
        {**chunk, "embedding": vector.tolist()}
        for chunk, vector in zip(chunks, vectors, strict=True)
    ]


def main() -> None:
    parser = argparse.ArgumentParser(
        description="Generate embeddings for a PDF as JSON."
    )
    parser.add_argument("pdf", type=Path, help="Path to a PDF file")
    parser.add_argument(
        "--chunk-size",
        type=int,
        default=DEFAULT_CHUNK_SIZE,
        help="Maximum words per chunk",
    )
    parser.add_argument(
        "--overlap",
        type=int,
        default=DEFAULT_OVERLAP,
        help="Shared words between chunks",
    )
    args = parser.parse_args()

    try:
        chunks = chunk_pages(
            ingest_pdf(args.pdf), chunk_size=args.chunk_size, overlap=args.overlap
        )
        embedded = (
            embed_chunks(chunks, SentenceTransformer(MODEL_NAME)) if chunks else []
        )
    except (
        OSError,
        ValueError,
        RuntimeError,
        pymupdf.FileDataError,
        pymupdf.FileNotFoundError,
    ) as error:
        parser.exit(1, f"Could not embed {args.pdf}: {error}\n")

    payload: EmbeddingPayload = {"model": MODEL_NAME, "chunks": embedded}
    print(json.dumps(payload))


if __name__ == "__main__":
    main()
