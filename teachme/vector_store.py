"""Save and search local TeachMe FAISS indexes."""

import argparse
import json
from pathlib import Path
from tempfile import TemporaryDirectory
from typing import Protocol, TypedDict

import faiss
from sentence_transformers import SentenceTransformer

from teachme.embeddings import EmbeddedChunk, read_embeddings
from teachme.pdf_ingestion import PDFPage
from teachme.vector_search import DEFAULT_TOP_K, SearchHit, build_index, search_index

SEARCH_MODES = ("semantic", "keyword", "hybrid")
DEFAULT_SEARCH_MODE = "semantic"


class IndexMetadata(TypedDict):
    model: str
    chunks: list[PDFPage]


def save_index(directory: Path, model_name: str, chunks: list[EmbeddedChunk]) -> None:
    """Publish an index and its matching metadata together in a new directory."""
    if directory.exists():
        raise FileExistsError(f"Index directory already exists: {directory}")

    index = build_index(chunks)
    metadata: IndexMetadata = {
        "model": model_name,
        "chunks": [
            {"source": chunk["source"], "page": chunk["page"], "text": chunk["text"]}
            for chunk in chunks
        ],
    }

    directory.parent.mkdir(parents=True, exist_ok=True)
    with TemporaryDirectory(dir=directory.parent) as temp:
        staged = Path(temp) / "index"
        staged.mkdir()
        faiss.write_index(index, str(staged / "index.faiss"))
        (staged / "chunks.json").write_text(json.dumps(metadata), encoding="utf-8")
        staged.rename(directory.resolve())


def load_index(directory: Path) -> tuple[faiss.IndexFlatIP, IndexMetadata]:
    """Load a FAISS index and the citation metadata for its rows."""
    metadata_path = directory / "chunks.json"
    index_path = directory / "index.faiss"
    if not metadata_path.is_file() or not index_path.is_file():
        raise FileNotFoundError(
            f"No complete index at {directory}. "
            "Build it with python -m teachme.vector_store build."
        )

    metadata: IndexMetadata = json.loads(metadata_path.read_text(encoding="utf-8"))
    index = faiss.read_index(str(index_path))
    if not isinstance(index, faiss.IndexFlatIP):
        raise ValueError("The saved index is not a FAISS IndexFlatIP.")
    if index.ntotal != len(metadata["chunks"]):
        raise ValueError("The index and chunk metadata have different row counts.")
    return index, metadata


class Retriever:
    """Reuse a saved index and embedding model across searches."""

    def __init__(self, directory: Path) -> None:
        self.index, metadata = load_index(directory)
        self.chunks = metadata["chunks"]
        self.model = SentenceTransformer(metadata["model"])

    def search(
        self,
        question: str,
        top_k: int = DEFAULT_TOP_K,
        *,
        search_query: str | None = None,
    ) -> list[SearchHit]:
        """Return the highest-scoring passages and their citations."""
        return search_index(
            self.index, self.chunks, search_query or question, self.model, top_k
        )


class PassageRetriever(Protocol):
    def search(
        self,
        question: str,
        top_k: int = DEFAULT_TOP_K,
        *,
        search_query: str | None = None,
    ) -> list[SearchHit]: ...


def add_retrieval_source(parser: argparse.ArgumentParser) -> None:
    sources = parser.add_mutually_exclusive_group(required=True)
    sources.add_argument(
        "directory", nargs="?", type=Path, help="Saved FAISS index directory"
    )
    sources.add_argument("--collection", help="PostgreSQL collection name")
    add_search_options(parser)


def add_search_options(parser: argparse.ArgumentParser) -> None:
    """Add the search mode and metadata options for PostgreSQL retrieval."""
    parser.add_argument(
        "--mode",
        choices=SEARCH_MODES,
        default=DEFAULT_SEARCH_MODE,
        help="Retrieval mode (default: semantic)",
    )
    parser.add_argument(
        "--rerank",
        action="store_true",
        help="Rerank PostgreSQL results with a cross-encoder",
    )
    parser.add_argument("--chapter", help="Exact chapter code")
    parser.add_argument("--source", help="Exact source filename or URL")
    parser.add_argument("--page", type=int, help="PDF page number, starting at 1")


def open_retriever(
    directory: Path | None,
    collection: str | None,
    chapter: str | None = None,
    *,
    source: str | None = None,
    page: int | None = None,
    mode: str = DEFAULT_SEARCH_MODE,
    rerank: bool = False,
) -> PassageRetriever:
    if collection is not None and directory is None:
        from teachme.postgres_store import PostgresRetriever

        return PostgresRetriever(
            collection, chapter, source=source, page=page, mode=mode, rerank=rerank
        )
    if directory is not None and collection is None:
        if any(value is not None for value in (chapter, source, page)):
            raise ValueError("Metadata filters require a PostgreSQL --collection.")
        if mode != DEFAULT_SEARCH_MODE:
            raise ValueError(
                "Keyword and hybrid searches require a PostgreSQL --collection."
            )
        if rerank:
            raise ValueError("--rerank requires a PostgreSQL --collection.")
        return Retriever(directory)
    raise ValueError(
        "Provide either a saved index directory or a PostgreSQL collection."
    )


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    commands = parser.add_subparsers(dest="command", required=True)

    build = commands.add_parser("build", help="Save an index from embeddings JSON")
    build.add_argument("embeddings", type=Path)
    build.add_argument("directory", type=Path, help="New directory for the saved index")

    search = commands.add_parser("search", help="Search an existing local index")
    search.add_argument("directory", type=Path)
    search.add_argument("question")
    search.add_argument("--top-k", type=int, default=DEFAULT_TOP_K)

    args = parser.parse_args()
    try:
        if args.command == "build":
            payload = read_embeddings(args.embeddings)
            save_index(args.directory, payload["model"], payload["chunks"])
            print(f"Saved {len(payload['chunks'])} chunks to {args.directory}")
        else:
            hits = Retriever(args.directory).search(args.question, args.top_k)
            print(json.dumps(hits, indent=2))
    except (OSError, ValueError, RuntimeError, TypeError, KeyError) as error:
        parser.exit(1, f"Could not {args.command} index: {error}\n")


if __name__ == "__main__":
    main()
