"""Shared catalogue for TeachMe's indexed subjects and documents."""

from pydantic import BaseModel, Field

from teachme.exam_formats import curriculum
from teachme.postgres_store import database
from teachme.vector_search import SearchHit

COLLECTION_LABELS = {
    "sec-2027-a-math": "G3 Additional Mathematics",
    "sec-2027-e-math": "G3 Mathematics",
    "sec-2027-physics": "G3 Physics",
    "sec-2027-chemistry": "G3 Chemistry",
    "sec-2027-biology": "G3 Biology",
}


class SourceDocument(BaseModel):
    source: str
    pages: int
    chunks: int


class DocumentCollection(BaseModel):
    id: str
    label: str
    chapters: list[str]
    chapter_titles: dict[str, str] = Field(default_factory=dict)
    documents: list[SourceDocument]


class MaterialPassage(BaseModel):
    source: str
    page: int | None
    text: str
    score: float


class MaterialSearchResult(BaseModel):
    passages: list[MaterialPassage]


def chapter_starter_passages(collection: str, chapter: str) -> list[SearchHit]:
    """Read the curated reference for exactly the requested syllabus chapter."""
    if collection not in COLLECTION_LABELS:
        return []
    subject = curriculum()[collection.removeprefix("sec-2027-")]
    source = f"TeachMe starter notes ({subject['code']} {chapter})"
    with database() as connection:
        rows = connection.execute(
            "SELECT source, page, text FROM teachme_chunks "
            "WHERE collection = %s AND chapter = %s AND source = %s ORDER BY position LIMIT 3",
            (collection, chapter, source),
        ).fetchall()
    return [{"source": name, "page": page, "text": value, "score": 0.0} for name, page, value in rows]


def list_document_collections() -> list[DocumentCollection]:
    """List indexed collections, sources and chapter metadata."""
    with database() as connection:
        rows = connection.execute(
            """
            SELECT collection, source, count(DISTINCT page), count(*),
                   array_agg(DISTINCT chapter) FILTER (WHERE chapter IS NOT NULL)
            FROM teachme_chunks
            GROUP BY collection, source
            ORDER BY collection, source
            """
        ).fetchall()

    collections: dict[str, DocumentCollection] = {}
    for collection, source, pages, chunks, chapters in rows:
        if collection not in collections:
            label = source if collection.startswith("pdf-") else collection
            collections[collection] = DocumentCollection(
                id=collection,
                label=COLLECTION_LABELS.get(collection, label),
                chapters=[],
                documents=[],
            )
        item = collections[collection]
        item.chapters = sorted(set(item.chapters).union(chapters or ()))
        item.documents.append(SourceDocument(source=source, pages=pages, chunks=chunks))
    for key, subject in curriculum().items():
        item = collections.get(f"sec-2027-{key}")
        if item is None:
            continue
        titles = subject["chapter_titles"]
        known = [code for code in titles if code in item.chapters]
        item.chapter_titles = {code: titles[code] for code in known}
        item.chapters = [*known, *sorted(set(item.chapters) - set(known))]
    return sorted(collections.values(), key=lambda item: item.label.casefold())
