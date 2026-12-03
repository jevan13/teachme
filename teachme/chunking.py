"""Split extracted PDF pages into overlapping chunks for retrieval."""

import argparse
import json
from collections.abc import Iterable
from pathlib import Path

import pymupdf

from teachme.pdf_ingestion import PDFPage, ingest_pdf

DEFAULT_CHUNK_SIZE = 150
DEFAULT_OVERLAP = 25


def chunk_pages(
    pages: Iterable[PDFPage],
    chunk_size: int = DEFAULT_CHUNK_SIZE,
    overlap: int = DEFAULT_OVERLAP,
) -> list[PDFPage]:
    """Split each page by word count while retaining its citation metadata."""
    if not 0 <= overlap < chunk_size:
        raise ValueError(
            "Chunk size must be positive and overlap must be smaller and non-negative."
        )

    chunks: list[PDFPage] = []
    step = chunk_size - overlap

    for page in pages:
        words = page["text"].split()
        for start in range(0, len(words), step):
            end = start + chunk_size
            chunks.append(
                {
                    "source": page["source"],
                    "page": page["page"],
                    "text": " ".join(words[start:end]),
                }
            )
            if end >= len(words):
                break

    return chunks


def main() -> None:
    parser = argparse.ArgumentParser(description="Extract and chunk a PDF as JSON.")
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
        pages = ingest_pdf(args.pdf)
        chunks = chunk_pages(pages, chunk_size=args.chunk_size, overlap=args.overlap)
    except (
        OSError,
        ValueError,
        pymupdf.FileDataError,
        pymupdf.FileNotFoundError,
    ) as error:
        parser.exit(1, f"Could not chunk {args.pdf}: {error}\n")

    print(json.dumps(chunks, indent=2))


if __name__ == "__main__":
    main()
