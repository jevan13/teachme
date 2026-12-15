"""Validate and store PDFs shared by the student and admin apps."""

import hashlib
import logging
import re
from pathlib import Path
from tempfile import NamedTemporaryFile

import pymupdf
from fastapi import HTTPException, UploadFile
from pydantic import BaseModel

PROJECT_ROOT = Path(__file__).resolve().parent.parent
UPLOAD_DIRECTORY = PROJECT_ROOT / "uploads"
MAX_PDF_BYTES = 20 * 1024 * 1024
UPLOAD_ID = re.compile(r"[0-9a-f]{24}-[a-zA-Z0-9._-]{1,80}\.pdf")
logger = logging.getLogger(__name__)


class UploadResult(BaseModel):
    filename: str
    stored_as: str
    bytes: int


def save_upload(content: bytes, filename: str) -> str:
    """Save a PDF with an atomic write and a filesystem-safe name."""
    stem = re.sub(r"[^a-zA-Z0-9._-]", "-", Path(filename).stem).strip(".-")
    digest = hashlib.sha256(content).hexdigest()[:24]
    stored_as = f"{digest}-{stem[:80] or 'document'}.pdf"
    UPLOAD_DIRECTORY.mkdir(parents=True, exist_ok=True)
    destination = UPLOAD_DIRECTORY / stored_as
    if destination.is_file():
        return stored_as

    staged = None
    try:
        with NamedTemporaryFile(dir=UPLOAD_DIRECTORY, suffix=".part", delete=False) as file:
            staged = Path(file.name)
            file.write(content)
        staged.replace(destination)
    finally:
        if staged is not None:
            staged.unlink(missing_ok=True)
    return stored_as


def upload_document(file: UploadFile) -> UploadResult:
    """Save a PDF for later use without writing to the retrieval database."""
    filename = (file.filename or "").replace("\\", "/").rsplit("/", 1)[-1].strip()
    if (
        not filename.lower().endswith(".pdf")
        or len(filename) > 240
        or not filename.isprintable()
    ):
        raise HTTPException(400, "Choose a PDF with a valid filename.")

    content = file.file.read(MAX_PDF_BYTES + 1)
    if len(content) > MAX_PDF_BYTES:
        raise HTTPException(413, "PDFs must be 20 MB or smaller.")
    if b"%PDF-" not in content[:1024]:
        raise HTTPException(400, "The upload is not a readable PDF.")

    try:
        with pymupdf.open(stream=content, filetype="pdf") as document:
            if not document.is_pdf or document.page_count < 1:
                raise ValueError("Expected a PDF with at least one page.")
    except (ValueError, pymupdf.FileDataError) as error:
        raise HTTPException(400, "The PDF could not be read.") from error

    try:
        stored_as = save_upload(content, filename)
    except OSError as error:
        logger.warning("PDF storage unavailable: %s", error)
        raise HTTPException(503, "The PDF could not be saved.") from error

    return UploadResult(filename=filename, stored_as=stored_as, bytes=len(content))
