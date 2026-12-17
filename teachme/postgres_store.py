"""Store TeachMe passages and embeddings in PostgreSQL with pgvector."""

import argparse
import hashlib
import json
import os
from collections.abc import Iterator, Sequence
from contextlib import contextmanager
from functools import lru_cache
from pathlib import Path
from typing import TypedDict, cast

import numpy as np
import psycopg
from dotenv import dotenv_values
from pgvector.psycopg import register_vector
from psycopg.rows import dict_row
from sentence_transformers import CrossEncoder, SentenceTransformer

from teachme.embeddings import read_embeddings
from teachme.pdf_ingestion import PDFPage
from teachme.reranking import RERANK_CANDIDATES, RERANK_MODEL, rerank_passages
from teachme.vector_search import DEFAULT_TOP_K, SearchHit
from teachme.vector_store import (
    DEFAULT_SEARCH_MODE,
    SEARCH_MODES,
    add_search_options,
    load_index,
)

DIMENSIONS = 384
HYBRID_CANDIDATES = 20
RRF_OFFSET = 60

METADATA_FILTERS = """
    (%(collection)s::text IS NULL OR collection = %(collection)s)
    AND (%(chapter)s::text IS NULL OR chapter = %(chapter)s)
    AND (%(source)s::text IS NULL OR source = %(source)s)
    AND (%(page)s::integer IS NULL OR page = %(page)s)
"""
SEMANTIC_SEARCH = f"""
    SELECT collection, position, source, page, text, 1 - (embedding <=> %(query)s) AS score
    FROM teachme_chunks
    WHERE {METADATA_FILTERS}
    ORDER BY embedding <=> %(query)s, collection, position
    LIMIT %(limit)s
"""
KEYWORD_SEARCH = f"""
    WITH keywords AS (
        SELECT websearch_to_tsquery('english', %(question)s) AS terms
    )
    SELECT collection, position, source, page, text,
           ts_rank_cd(to_tsvector('english', text), terms) AS score
    FROM teachme_chunks CROSS JOIN keywords
    WHERE {METADATA_FILTERS}
      AND to_tsvector('english', text) @@ terms
    ORDER BY score DESC, collection, position
    LIMIT %(limit)s
"""


class RankedPassage(SearchHit):
    collection: str
    position: int


def fuse_rankings(
    semantic: list[RankedPassage], keyword: list[RankedPassage], top_k: int
) -> list[RankedPassage]:
    """Fuse ranks by row ID so duplicate hits receive credit from both searches."""
    combined: dict[tuple[str, int], RankedPassage] = {}
    for ranking in (semantic, keyword):
        for rank, hit in enumerate(ranking, start=1):
            key = (hit["collection"], hit["position"])
            passage = combined.setdefault(key, {**hit, "score": 0.0})
            passage["score"] += 1 / (RRF_OFFSET + rank)

    return sorted(
        combined.values(), key=lambda hit: (-hit["score"], hit["collection"], hit["position"])
    )[:top_k]


class ChapterPassage(TypedDict):
    source: str
    page: int | None
    text: str
    chapter: str


@contextmanager
def database(*, autocommit: bool = False) -> Iterator[psycopg.Connection]:
    """Open a transaction against a configured or local database."""
    url = os.environ.get("TEACHME_DATABASE_URL")
    options = {"connect_timeout": 5, "autocommit": autocommit}
    if not url:
        password = os.environ.get("TEACHME_POSTGRES_PASSWORD") or dotenv_values(
            ".env.postgres"
        ).get("TEACHME_POSTGRES_PASSWORD")
        if not password:
            raise ValueError("Set TEACHME_DATABASE_URL or configure .env.postgres.")
        options.update(
            host="127.0.0.1",
            port=55432,
            dbname="teachme",
            user="teachme",
            password=password,
        )
    try:
        with psycopg.connect(url or "", **options) as connection:
            yield connection
    except psycopg.OperationalError as error:
        raise RuntimeError(
            "PostgreSQL connection failed. Check the server and TeachMe database settings."
        ) from error
    except psycopg.Error as error:
        message = error.diag.message_primary or type(error).__name__
        raise RuntimeError(f"PostgreSQL error: {message}") from error


def initialize() -> None:
    """Enable pgvector and initialize TeachMe application and checkpoint tables."""
    with database() as connection:
        connection.execute("CREATE EXTENSION IF NOT EXISTS vector")
        connection.execute("""
            CREATE TABLE IF NOT EXISTS teachme_collections (
                name text PRIMARY KEY,
                model text NOT NULL,
                fingerprint text NOT NULL
            )
        """)
        connection.execute("""
            CREATE TABLE IF NOT EXISTS teachme_chunks (
                collection text REFERENCES teachme_collections(name),
                position integer,
                source text NOT NULL,
                page integer NOT NULL CHECK (page > 0),
                text text NOT NULL,
                embedding vector(384) NOT NULL,
                PRIMARY KEY (collection, position)
            )
        """)
        connection.execute(
            "ALTER TABLE teachme_chunks ADD COLUMN IF NOT EXISTS chapter text"
        )
        connection.execute("ALTER TABLE teachme_chunks ALTER COLUMN page DROP NOT NULL")
        connection.execute("""
            CREATE INDEX IF NOT EXISTS teachme_chunks_collection_chapter_idx
            ON teachme_chunks (collection, chapter)
        """)
        connection.execute("""
            CREATE INDEX IF NOT EXISTS teachme_chunks_text_search_idx
            ON teachme_chunks USING gin (to_tsvector('english', text))
        """)
        connection.execute("""
            CREATE TABLE IF NOT EXISTS teachme_quizzes (
                id uuid PRIMARY KEY,
                quiz jsonb NOT NULL,
                submission text,
                result jsonb,
                CHECK ((submission IS NULL) = (result IS NULL))
            )
        """)
        connection.execute("""
            CREATE TABLE IF NOT EXISTS teachme_exams (
                id uuid PRIMARY KEY,
                exam jsonb NOT NULL,
                answers jsonb,
                grade jsonb,
                CHECK ((answers IS NULL) = (grade IS NULL))
            )
        """)
        connection.execute("""
            CREATE TABLE IF NOT EXISTS teachme_conversations (
                id uuid PRIMARY KEY
            )
        """)
        connection.execute("""
            CREATE TABLE IF NOT EXISTS teachme_conversation_turns (
                position bigint GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
                conversation_id uuid NOT NULL REFERENCES teachme_conversations (id) ON DELETE CASCADE,
                id uuid NOT NULL,
                message jsonb NOT NULL,
                result jsonb,
                abandoned boolean NOT NULL DEFAULT false,
                UNIQUE (conversation_id, id)
            )
        """)
        connection.execute("""
            CREATE INDEX IF NOT EXISTS teachme_conversation_turn_order
            ON teachme_conversation_turns (conversation_id, position)
        """)
        connection.execute("""
            CREATE UNIQUE INDEX IF NOT EXISTS teachme_conversation_pending_turn
            ON teachme_conversation_turns (conversation_id)
            WHERE result IS NULL AND NOT abandoned
        """)

    from teachme.checkpointing import checkpoint_saver

    with checkpoint_saver() as saver:
        saver.setup()


def import_collection(
    name: str,
    model: str,
    chunks: Sequence[PDFPage | ChapterPassage],
    vectors: np.ndarray,
) -> int:
    """Import all rows atomically and make an identical retry a no-op."""
    if not name.strip() or not model.strip() or not chunks:
        raise ValueError("A named collection needs a model and at least one passage.")
    vectors = np.asarray(vectors, dtype="<f4")
    if vectors.shape != (len(chunks), DIMENSIONS):
        raise ValueError(f"Expected one {DIMENSIONS}-number vector for each passage.")
    if not np.isfinite(vectors).all() or not np.allclose(
        np.linalg.norm(vectors, axis=1), 1.0, atol=1e-5
    ):
        raise ValueError("Chunk vectors must be finite and normalized to unit length.")

    metadata = [(chunk["source"], chunk["page"], chunk["text"]) for chunk in chunks]
    chapters = [chunk.get("chapter") for chunk in chunks]
    digest = collection_fingerprint(model, metadata, chapters, vectors)

    with database() as connection:
        register_vector(connection)
        inserted = connection.execute(
            """
            INSERT INTO teachme_collections (name, model, fingerprint)
            VALUES (%s, %s, %s)
            ON CONFLICT (name) DO NOTHING
            RETURNING name
            """,
            (name, model, digest),
        ).fetchone()
        if inserted is None:
            existing = connection.execute(
                "SELECT fingerprint FROM teachme_collections WHERE name = %s", (name,)
            ).fetchone()
            if existing is None or existing[0] != digest:
                raise ValueError(
                    f"Collection {name!r} already exists with different content."
                )
            return len(chunks)

        with connection.cursor() as cursor:
            cursor.executemany(
                """
                INSERT INTO teachme_chunks (collection, position, source, page, text, chapter, embedding)
                VALUES (%s, %s, %s, %s, %s, %s, %s)
                """,
                (
                    (name, position, *citation, chapter, vector)
                    for position, (citation, chapter, vector) in enumerate(
                        zip(metadata, chapters, vectors, strict=True)
                    )
                ),
            )
    return len(chunks)


def collection_fingerprint(
    model: str, metadata: Sequence[tuple[str, int | None, str]], chapters: Sequence[str | None],
    vectors: np.ndarray,
) -> str:
    identity = [model, metadata, chapters] if any(chapters) else [model, metadata]
    fingerprint = hashlib.sha256(json.dumps(identity).encode("utf-8"))
    fingerprint.update(vectors.astype("<f4", copy=False).tobytes())
    return fingerprint.hexdigest()


def refresh_starter_passages(
    name: str, model: str, source_prefix: str, chunks: Sequence[ChapterPassage], vectors: np.ndarray,
) -> int:
    """Refresh one syllabus collection's managed starter notes in a single transaction."""
    if not name.startswith("sec-2027-") or not source_prefix.startswith("TeachMe starter notes ("):
        raise ValueError("Starter-note refresh requires a managed syllabus collection.")
    metadata = [(item["source"], item["page"], item["text"], item["chapter"]) for item in chunks]
    if any(not source.startswith(source_prefix) for source, _, _, _ in metadata):
        raise ValueError("The refresh includes a source outside the managed starter notes.")
    vectors = np.asarray(vectors, dtype="<f4")
    if vectors.shape != (len(chunks), DIMENSIONS) or not np.isfinite(vectors).all() or not np.allclose(
        np.linalg.norm(vectors, axis=1), 1.0, atol=1e-5,
    ):
        raise ValueError("Starter notes need one finite, normalized embedding per passage.")
    with database() as connection:
        register_vector(connection)
        collection = connection.execute(
            "SELECT model FROM teachme_collections WHERE name = %s FOR UPDATE", (name,),
        ).fetchone()
        if collection != (model,):
            raise ValueError(f"Build the existing syllabus collection {name!r} with {model} first.")
        rows = connection.execute(
            "SELECT position, source, page, text, chapter, embedding::real[] FROM teachme_chunks "
            "WHERE collection = %s ORDER BY position", (name,),
        ).fetchall()
        current = [row[1:5] for row in rows if row[1].startswith(source_prefix)]
        if current == metadata:
            return len(chunks)
        remaining = [row for row in rows if not row[1].startswith(source_prefix)]
        if not remaining and not chunks:
            raise ValueError(f"The refresh would leave {name!r} empty.")
        first_position = remaining[-1][0] + 1 if remaining else 0
        connection.execute(
            "DELETE FROM teachme_chunks WHERE collection = %s AND starts_with(source, %s)", (name, source_prefix),
        )
        with connection.cursor() as cursor:
            cursor.executemany(
                """
                INSERT INTO teachme_chunks (collection, position, source, page, text, chapter, embedding)
                VALUES (%s, %s, %s, %s, %s, %s, %s)
                """, (
                    (name, position, *item, vector)
                    for position, (item, vector) in enumerate(zip(metadata, vectors, strict=True), first_position)
                ),
            )
        actual = [row[1:5] for row in remaining] + metadata
        actual_vectors = np.vstack([*(row[5] for row in remaining), *vectors])
        fingerprint = collection_fingerprint(
            model, [(source, page, value) for source, page, value, _ in actual],
            [chapter for _, _, _, chapter in actual], actual_vectors,
        )
        connection.execute("UPDATE teachme_collections SET fingerprint = %s WHERE name = %s", (fingerprint, name))
    return len(chunks)


def migrate_faiss(directory: Path, collection: str) -> int:
    """Transfer the saved vectors and their matching citations without re-embedding."""
    index, metadata = load_index(directory)
    vectors = index.reconstruct_n(0, index.ntotal)
    return import_collection(collection, metadata["model"], metadata["chunks"], vectors)


@lru_cache(maxsize=2)
def retrieval_model(model_name: str) -> SentenceTransformer:
    """Reuse a loaded embedding model across collections in the same process."""
    return SentenceTransformer(model_name)


@lru_cache(maxsize=1)
def reranking_model() -> CrossEncoder:
    return CrossEncoder(RERANK_MODEL)


class PostgresRetriever:
    """Search PostgreSQL by text, cosine similarity, or both."""

    def __init__(
        self,
        collection: str | None,
        chapter: str | None = None,
        *,
        source: str | None = None,
        page: int | None = None,
        mode: str = DEFAULT_SEARCH_MODE,
        rerank: bool = False,
    ) -> None:
        if mode not in SEARCH_MODES:
            raise ValueError(f"Unknown search mode {mode!r}.")
        if page is not None and page < 1:
            raise ValueError("PDF page numbers start at 1.")
        if source is not None and not source.strip():
            raise ValueError("The source filter must contain a filename or URL.")

        self.collection = collection
        self.chapter = chapter
        self.source = source
        self.page = page
        self.mode = mode
        with database() as connection:
            models = connection.execute(
                """
                SELECT DISTINCT model FROM teachme_collections
                WHERE (%s::text IS NULL OR name = %s)
                """,
                (collection, collection),
            ).fetchall()
            if not models and collection is not None:
                raise ValueError(f"No PostgreSQL collection named {collection!r}.")
            if chapter is not None:
                if collection is None:
                    raise ValueError("Choose a subject before filtering by chapter.")
                found = connection.execute(
                    "SELECT 1 FROM teachme_chunks WHERE collection = %s AND chapter = %s LIMIT 1",
                    (collection, chapter),
                ).fetchone()
                if found is None:
                    raise ValueError(
                        f"No chapter {chapter!r} in PostgreSQL collection {collection!r}."
                    )

        if mode != "keyword" and len(models) > 1:
            raise ValueError(
                "The subjects use different embedding models. Choose one subject or use keyword search."
            )
        self.model = retrieval_model(models[0][0]) if mode != "keyword" and models else None
        self.reranking_model = reranking_model() if rerank else None

    def search(
        self,
        question: str,
        top_k: int = DEFAULT_TOP_K,
        *,
        search_query: str | None = None,
    ) -> list[SearchHit]:
        if top_k < 1 or not question.strip():
            raise ValueError("Provide a nonblank question and a positive top-k.")
        if self.mode != "keyword" and self.model is None:
            return []
        retrieval_query = search_query or question
        candidate_count = top_k
        if self.reranking_model is not None:
            candidate_count = max(top_k, RERANK_CANDIDATES)
        limit = candidate_count
        if self.mode == "hybrid":
            limit = max(limit, HYBRID_CANDIDATES)
        parameters = {
            "question": retrieval_query,
            "collection": self.collection,
            "chapter": self.chapter,
            "source": self.source,
            "page": self.page,
            "limit": limit,
        }
        if self.model is not None:
            query = self.model.encode(
                retrieval_query, normalize_embeddings=True, show_progress_bar=False
            )
            if (
                query.shape != (DIMENSIONS,)
                or not np.isfinite(query).all()
                or not query.any()
            ):
                raise ValueError(
                    "The question embedding is invalid for this collection."
                )
            parameters["query"] = query

        semantic: list[RankedPassage] = []
        keyword: list[RankedPassage] = []
        with database() as connection:
            if self.model is not None:
                register_vector(connection)
            with connection.cursor(row_factory=dict_row) as cursor:
                if self.mode != "keyword":
                    cursor.execute(SEMANTIC_SEARCH, parameters)
                    semantic = cast(list[RankedPassage], cursor.fetchall())
                if self.mode != "semantic":
                    cursor.execute(KEYWORD_SEARCH, parameters)
                    keyword = cast(list[RankedPassage], cursor.fetchall())

        if self.mode == "hybrid":
            matches = fuse_rankings(semantic, keyword, candidate_count)
        else:
            matches = semantic if self.mode == "semantic" else keyword
        passages: list[SearchHit] = [
            {
                "source": hit["source"],
                "page": hit["page"],
                "text": hit["text"],
                "score": hit["score"],
            }
            for hit in matches
        ]
        if self.reranking_model is not None:
            passages = rerank_passages(question, passages, self.reranking_model)
        return passages[:top_k]


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    commands = parser.add_subparsers(dest="command", required=True)
    commands.add_parser("init", help="Enable pgvector and create TeachMe tables")

    migrate = commands.add_parser("migrate", help="Import a saved FAISS index")
    migrate.add_argument("directory", type=Path)
    migrate.add_argument("collection")

    build = commands.add_parser("build", help="Import embeddings JSON")
    build.add_argument("embeddings", type=Path)
    build.add_argument("collection")

    search = commands.add_parser("search", help="Search a PostgreSQL collection")
    search.add_argument("collection")
    search.add_argument("question")
    search.add_argument("--top-k", type=int, default=DEFAULT_TOP_K)
    add_search_options(search)
    chapters = commands.add_parser("chapters", help="List the indexed chapters")
    chapters.add_argument("collection")

    args = parser.parse_args()
    try:
        if args.command == "init":
            initialize()
            print("PostgreSQL tables and vector extension are ready.")
        elif args.command == "migrate":
            count = migrate_faiss(args.directory, args.collection)
            print(f"PostgreSQL collection {args.collection!r} has {count} passages.")
        elif args.command == "build":
            payload = read_embeddings(args.embeddings)
            chunks = payload["chunks"]
            vectors = np.asarray(
                [chunk["embedding"] for chunk in chunks], dtype=np.float32
            )
            count = import_collection(
                args.collection, payload["model"], chunks, vectors
            )
            print(f"PostgreSQL collection {args.collection!r} has {count} passages.")
        elif args.command == "chapters":
            with database() as connection:
                rows = connection.execute(
                    """
                    SELECT chapter, count(*)
                    FROM teachme_chunks
                    WHERE collection = %s AND chapter IS NOT NULL
                    GROUP BY chapter ORDER BY chapter
                    """,
                    (args.collection,),
                ).fetchall()
            print(json.dumps(dict(rows), indent=2))
        else:
            retriever = PostgresRetriever(
                args.collection,
                args.chapter,
                source=args.source,
                page=args.page,
                mode=args.mode,
                rerank=args.rerank,
            )
            results = retriever.search(args.question, args.top_k)
            print(json.dumps(results, indent=2))
    except (OSError, ValueError, RuntimeError, TypeError, KeyError) as error:
        parser.exit(1, f"PostgreSQL {args.command} failed: {error}\n")


if __name__ == "__main__":
    main()
