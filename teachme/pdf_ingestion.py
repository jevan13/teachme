"""Extract page text and citation metadata from a PDF."""

import argparse
import json
from pathlib import Path
from typing import TypedDict

import pymupdf


class PDFPage(TypedDict):
    source: str
    page: int
    text: str


def ingest_pdf(pdf_path: str | Path) -> list[PDFPage]:
    """Return text-bearing pages with their original 1-based page numbers."""
    path = Path(pdf_path)
    pages: list[PDFPage] = []

    with pymupdf.open(path) as document:
        if not document.is_pdf:
            raise ValueError("The input must be a PDF.")
        if document.needs_pass:
            raise ValueError("The PDF is password-protected.")

        for page_number, page in enumerate(document, start=1):
            text = page.get_text(sort=True).strip()
            if text:
                pages.append({"source": path.name, "page": page_number, "text": text})

    return pages


def main() -> None:
    parser = argparse.ArgumentParser(description="Extract PDF pages as JSON.")
    parser.add_argument("pdf", type=Path, help="Path to a PDF file")
    args = parser.parse_args()

    try:
        pages = ingest_pdf(args.pdf)
    except (
        OSError,
        ValueError,
        pymupdf.FileDataError,
        pymupdf.FileNotFoundError,
    ) as error:
        parser.exit(1, f"Could not ingest {args.pdf}: {error}\n")

    print(json.dumps(pages, indent=2))


if __name__ == "__main__":
    main()
