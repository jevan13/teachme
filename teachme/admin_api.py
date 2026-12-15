"""Local operator API for PDF review and indexing."""

import logging
import os
from pathlib import Path
from secrets import compare_digest
from typing import Annotated

import numpy as np
import pymupdf
from dotenv import dotenv_values
from fastapi import APIRouter, Depends, FastAPI, File, HTTPException, UploadFile
from fastapi.responses import RedirectResponse, Response
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from pydantic import BaseModel
from starlette.middleware.trustedhost import TrustedHostMiddleware

from teachme import uploads
from teachme.chunking import chunk_pages
from teachme.embeddings import MODEL_NAME, embed_chunks
from teachme.pdf_ingestion import ingest_pdf
from teachme.postgres_store import database, import_collection, retrieval_model
from teachme.uploads import UploadResult, upload_document

COLLECTION_PREFIX = "pdf-upload-"
ADMIN_CONFIG = uploads.PROJECT_ROOT / ".env.admin"
bearer = HTTPBearer(auto_error=False)
logger = logging.getLogger(__name__)


def require_admin(
    credentials: Annotated[HTTPAuthorizationCredentials | None, Depends(bearer)],
) -> None:
    token = os.environ.get("TEACHME_ADMIN_TOKEN") or dotenv_values(ADMIN_CONFIG).get(
        "TEACHME_ADMIN_TOKEN"
    )
    if not token:
        raise HTTPException(503, "Set TEACHME_ADMIN_TOKEN to enable admin access.")
    if not credentials or not compare_digest(
        credentials.credentials.encode("utf-8"), token.encode("utf-8")
    ):
        raise HTTPException(401, "A valid admin token is required.", {"WWW-Authenticate": "Bearer"})


class SavedPDF(BaseModel):
    id: str
    bytes: int


class IndexedPDF(BaseModel):
    id: str
    collection: str
    source: str
    chunks: int


app = FastAPI(
    title="TeachMe Admin",
    description="Review saved PDFs and manage which ones are searchable.",
    redoc_url=None,
)
app.add_middleware(TrustedHostMiddleware, allowed_hosts=["127.0.0.1", "localhost"])


@app.get("/", include_in_schema=False)
def home() -> RedirectResponse:
    return RedirectResponse("/docs")


router = APIRouter(dependencies=[Depends(require_admin)])


def validated_id(document_id: str) -> str:
    if not uploads.UPLOAD_ID.fullmatch(document_id):
        raise HTTPException(404, "PDF not found.")
    return document_id


def upload_path(document_id: str) -> Path:
    path = uploads.UPLOAD_DIRECTORY / validated_id(document_id)
    if path.is_symlink() or not path.is_file():
        raise HTTPException(404, "PDF not found.")
    return path


@router.get("/uploads")
def list_uploads() -> list[SavedPDF]:
    """List PDFs awaiting review and other saved files."""
    saved = []
    for path in sorted(uploads.UPLOAD_DIRECTORY.glob("*.pdf")):
        if not uploads.UPLOAD_ID.fullmatch(path.name) or path.is_symlink():
            continue
        try:
            if path.is_file():
                saved.append(SavedPDF(id=path.name, bytes=path.stat().st_size))
        except FileNotFoundError:
            continue
    return saved


@router.post("/uploads", status_code=201)
def add_upload(file: Annotated[UploadFile, File(description="PDF file")]) -> UploadResult:
    """Save a PDF in the review folder."""
    return upload_document(file)


@router.get(
    "/uploads/{document_id}",
    response_class=Response,
    responses={200: {"content": {"application/pdf": {"schema": {"type": "string", "format": "binary"}}}}},
)
def download_upload(document_id: str) -> Response:
    """Download the original PDF."""
    try:
        content = upload_path(document_id).read_bytes()
    except FileNotFoundError as error:
        raise HTTPException(404, "PDF not found.") from error
    return Response(
        content,
        media_type="application/pdf",
        headers={
            "Content-Disposition": f'attachment; filename="{document_id}"',
            "Cache-Control": "no-store",
            "X-Content-Type-Options": "nosniff",
        },
    )


@router.delete("/uploads/{document_id}", status_code=204)
def delete_upload(document_id: str) -> None:
    """Delete the saved file. Searchable copies can be removed separately."""
    upload_path(document_id).unlink(missing_ok=True)


@router.get("/indexed-documents")
def list_indexed_documents() -> list[IndexedPDF]:
    """List PDFs added to search through the admin app."""
    try:
        with database() as connection:
            rows = connection.execute(
                """
                SELECT collection, source, count(*)
                FROM teachme_chunks
                WHERE starts_with(collection, %s)
                GROUP BY collection, source
                ORDER BY collection
                """,
                (COLLECTION_PREFIX,),
            ).fetchall()
    except RuntimeError as error:
        logger.warning("Could not list indexed PDFs: %s", error)
        raise HTTPException(503, "The TeachMe database is unavailable.") from error
    return [
        IndexedPDF(
            id=collection.removeprefix(COLLECTION_PREFIX),
            collection=collection,
            source=source,
            chunks=count,
        )
        for collection, source, count in rows
    ]


@router.put("/indexed-documents/{document_id}")
def index_upload(document_id: str) -> IndexedPDF:
    """Publish a saved PDF as a searchable collection."""
    path = upload_path(document_id)
    collection = COLLECTION_PREFIX + document_id
    source = document_id.split("-", 1)[1]
    try:
        pages = ingest_pdf(path)
    except (FileNotFoundError, pymupdf.FileNotFoundError) as error:
        raise HTTPException(404, "PDF not found.") from error
    except (ValueError, pymupdf.FileDataError) as error:
        raise HTTPException(422, "The PDF could not be read or is password-protected.") from error
    if not pages:
        raise HTTPException(422, "The PDF has no extractable text. Use a searchable PDF.")
    for page in pages:
        page["source"] = source

    chunks = chunk_pages(pages)
    try:
        embedded = embed_chunks(chunks, retrieval_model(MODEL_NAME))
        vectors = np.asarray([item["embedding"] for item in embedded], dtype=np.float32)
        count = import_collection(collection, MODEL_NAME, chunks, vectors)
    except (OSError, RuntimeError) as error:
        logger.warning("Could not index PDF: %s", error)
        raise HTTPException(503, "The indexing service is unavailable.") from error
    except ValueError as error:
        raise HTTPException(409, str(error)) from error
    return IndexedPDF(id=document_id, collection=collection, source=source, chunks=count)


@router.delete("/indexed-documents/{document_id}", status_code=204)
def unindex_document(document_id: str) -> None:
    """Remove a PDF from search while keeping any saved original."""
    collection = COLLECTION_PREFIX + validated_id(document_id)
    try:
        with database() as connection:
            existing = connection.execute(
                "SELECT name FROM teachme_collections WHERE name = %s FOR UPDATE",
                (collection,),
            ).fetchone()
            if existing is None:
                raise HTTPException(404, "Indexed PDF not found.")
            connection.execute("DELETE FROM teachme_chunks WHERE collection = %s", (collection,))
            connection.execute("DELETE FROM teachme_collections WHERE name = %s", (collection,))
    except RuntimeError as error:
        logger.warning("Could not remove indexed PDF: %s", error)
        raise HTTPException(503, "The TeachMe database is unavailable.") from error



app.include_router(router)
