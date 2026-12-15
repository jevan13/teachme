"""Local HTTP API and browser interface for TeachMe."""

import json
import logging
from contextlib import ExitStack
from pathlib import Path
from typing import Annotated, Literal

from fastapi import FastAPI, File, HTTPException, UploadFile
from fastapi.responses import FileResponse, HTMLResponse
from fastapi.staticfiles import StaticFiles
from openai import OpenAIError
from pydantic import BaseModel, Field, StringConstraints

from teachme.answer import (
    DEFAULT_MODEL,
    AnswerResult,
    abstained_answer,
    create_client,
    generate_answer_result,
    openai_error_message,
)
from teachme.postgres_store import PostgresRetriever, database
from teachme.prompting import ConversationTurn, build_retrieved_prompt
from teachme.query_rewriting import rewrite_query
from teachme.uploads import PROJECT_ROOT, UploadResult, upload_document

WEB_DIRECTORY = Path(__file__).with_name("web")
CURRICULUM = PROJECT_ROOT / "data" / "sec-g3-2027" / "curriculum.json"
logger = logging.getLogger(__name__)

COLLECTION_LABELS = {
    "sec-2027-a-math": "G3 Additional Mathematics",
    "sec-2027-e-math": "G3 Mathematics",
    "sec-2027-physics": "G3 Physics",
    "sec-2027-chemistry": "G3 Chemistry",
    "sec-2027-biology": "G3 Biology",
}

NonemptyText = Annotated[str, StringConstraints(strip_whitespace=True, min_length=1)]
QuestionText = Annotated[NonemptyText, Field(max_length=4000)]


class HistoryEntry(BaseModel):
    question: QuestionText
    answer: Annotated[NonemptyText, Field(max_length=16000)]


class QuestionRequest(BaseModel):
    collection: Annotated[NonemptyText, Field(max_length=240)] | None = None
    question: QuestionText
    chapter: Annotated[NonemptyText, Field(max_length=80)] | None = None
    mode: Literal["semantic", "keyword", "hybrid"] = "hybrid"
    top_k: Annotated[int, Field(ge=1, le=20)] = 3
    rerank: bool = False
    rewrite: bool = False
    history: Annotated[list[HistoryEntry], Field(max_length=5)] = Field(default_factory=list)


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


app = FastAPI(title="TeachMe", description="Study questions and PDF uploads")
app.mount("/assets", StaticFiles(directory=WEB_DIRECTORY), name="assets")


@app.get("/", response_class=HTMLResponse, include_in_schema=False)
def home() -> FileResponse:
    return FileResponse(
        WEB_DIRECTORY / "index.html", media_type="text/html", headers={"Cache-Control": "no-cache"}
    )


@app.get("/documents")
def list_documents() -> list[DocumentCollection]:
    """List the sources and chapter filters available for each collection."""
    try:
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
    except RuntimeError as error:
        logger.warning("Document database unavailable: %s", error)
        raise HTTPException(503, "The TeachMe database is unavailable.") from error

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
    curriculum = json.loads(CURRICULUM.read_text(encoding="utf-8"))
    for key, subject in curriculum.items():
        item = collections.get(f"sec-2027-{key}")
        if item is None:
            continue
        titles = subject["chapter_titles"]
        known = [code for code in titles if code in item.chapters]
        item.chapter_titles = {code: titles[code] for code in known}
        item.chapters = [*known, *sorted(set(item.chapters) - set(known))]
    return sorted(collections.values(), key=lambda item: item.label.casefold())


@app.post("/documents")
def save_document(file: Annotated[UploadFile, File(description="PDF file")]) -> UploadResult:
    """Accept a PDF upload for later review."""
    return upload_document(file)


@app.post("/ask")
def ask(request: QuestionRequest) -> AnswerResult:
    """Retrieve evidence and answer a question from the selected collection."""
    history: list[ConversationTurn] = [
        {"question": turn.question, "answer": turn.answer} for turn in request.history
    ]
    try:
        retriever = PostgresRetriever(
            request.collection, request.chapter, mode=request.mode, rerank=request.rerank
        )
        with ExitStack() as stack:
            client = None
            query = None
            if request.rewrite or history:
                client = stack.enter_context(create_client())
                query = rewrite_query(request.question, client, DEFAULT_MODEL, history=history)
            prompt = build_retrieved_prompt(
                retriever, request.question, request.top_k, query, history=history
            )
            if not json.loads(prompt["input"])["passages"]:
                return abstained_answer()
            if client is None:
                client = stack.enter_context(create_client())
            return generate_answer_result(prompt, client)
    except OpenAIError as error:
        raise HTTPException(502, openai_error_message(error)) from error
    except (RuntimeError, OSError) as error:
        logger.warning("Answer service unavailable: %s", error)
        raise HTTPException(503, "The TeachMe search service is unavailable.") from error
    except ValueError as error:
        raise HTTPException(422, str(error)) from error
