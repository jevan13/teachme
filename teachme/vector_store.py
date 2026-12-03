"""Save and search local TeachMe FAISS indexes."""

import argparse
import json
from pathlib import Path
from tempfile import TemporaryDirectory
from typing import TypedDict

import faiss
from sentence_transformers import SentenceTransformer

from teachme.embeddings import EmbeddedChunk, read_embeddings
from teachme.pdf_ingestion import PDFPage
from teachme.vector_search import DEFAULT_TOP_K, SearchHit, build_index, search_index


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

    def search(self, question: str, top_k: int = DEFAULT_TOP_K) -> list[SearchHit]:
        """Return the highest-scoring passages and their citations."""
        return search_index(self.index, self.chunks, question, self.model, top_k)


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
