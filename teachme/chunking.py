"""Split extracted PDF pages into overlapping chunks for retrieval."""

import argparse
import json
from collections.abc import Iterable
from pathlib import Path

import pymupdf

from teachme.pdf_ingestion import PDFPage, ingest_pdf

DEFAULT_CHUNK_SIZE = 150
DEFAULT_OVERLAP = 25


def chunk_text(
    text: str, chunk_size: int = DEFAULT_CHUNK_SIZE, overlap: int = DEFAULT_OVERLAP
) -> list[str]:
    """Split one passage into overlapping word windows."""
    if not 0 <= overlap < chunk_size:
        raise ValueError(
            "Use a positive chunk size and overlap from 0 to chunk size minus 1."
        )

    words = text.split()
    chunks = []
    for start in range(0, len(words), chunk_size - overlap):
        end = start + chunk_size
        chunks.append(" ".join(words[start:end]))
        if end >= len(words):
            break
    return chunks


def chunk_pages(
    pages: Iterable[PDFPage],
    chunk_size: int = DEFAULT_CHUNK_SIZE,
    overlap: int = DEFAULT_OVERLAP,
) -> list[PDFPage]:
    """Split each page by word count while retaining its citation metadata."""
    if not 0 <= overlap < chunk_size:
        raise ValueError(
            "Use a positive chunk size and overlap from 0 to chunk size minus 1."
        )

    return [
        {**page, "text": text}
        for page in pages
        for text in chunk_text(page["text"], chunk_size, overlap)
    ]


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
