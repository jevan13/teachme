"""Local HTTP API and browser interface for TeachMe."""

import logging
from collections.abc import Callable
from pathlib import Path
from typing import Annotated, TypeVar, cast
from uuid import UUID

from fastapi import Body, FastAPI, File, HTTPException, Response, UploadFile
from fastapi.responses import FileResponse, HTMLResponse
from fastapi.staticfiles import StaticFiles
from openai import APIStatusError, OpenAIError
from pydantic import BaseModel, Field

from teachme.answer import AnswerResult, openai_error_message
from teachme.conversations import (
    Conversation,
    ConversationConflict,
    ConversationMessage,
    ConversationNotFound,
    ConversationTurn,
    create_conversation,
    load_conversation,
    submit_turn,
)
from teachme.exam_formats import SUBJECT_PATTERNS, curriculum, paper_plan
from teachme.exam_models import ExamGrade, ExamPaper, ExamSelection, ExamSession, ExamSubmission
from teachme.exam_papers import (
    ExamAlreadyMarked,
    ExamNotFound,
    ExamVerificationError,
    generate_paper,
    mark_exam,
    resume_exam,
)
from teachme.postgres_store import database
from teachme.quiz_store import QuizAlreadyMarked, QuizNotFound
from teachme.study_models import QuestionRequest, StudyRequest, StudyResult, TutorRequest
from teachme.study_workflow import StudyVerificationError, model_step, run_study
from teachme.uploads import UploadResult, upload_document

WEB_DIRECTORY = Path(__file__).with_name("web")
logger = logging.getLogger(__name__)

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


app = FastAPI(title="TeachMe", description="Study questions, practice quizzes, and PDF uploads")
app.mount("/assets", StaticFiles(directory=WEB_DIRECTORY), name="assets")


@app.get("/", response_class=HTMLResponse, include_in_schema=False)
def home() -> FileResponse:
    return FileResponse(
        WEB_DIRECTORY / "index.html", media_type="text/html", headers={"Cache-Control": "no-cache"}
    )


@app.get("/exams", response_class=HTMLResponse, include_in_schema=False)
def exams_page() -> FileResponse:
    return FileResponse(
        WEB_DIRECTORY / "exams.html", media_type="text/html", headers={"Cache-Control": "no-cache"}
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
    for key, subject in curriculum().items():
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
    return cast(AnswerResult, study(TutorRequest(action="ask", **request.model_dump())))


@app.post("/study")
def study(request: Annotated[StudyRequest, Body(discriminator="action")]) -> StudyResult:
    """Route a study request through the supervisor graph."""
    return study_response(lambda: run_study(request))


@app.post("/conversations", status_code=201)
def new_conversation(response: Response) -> Conversation:
    response.headers["Cache-Control"] = "no-store"
    return study_response(create_conversation)


@app.get("/conversations/{conversation_id}")
def get_conversation(conversation_id: UUID, response: Response) -> Conversation:
    response.headers["Cache-Control"] = "no-store"
    return study_response(lambda: load_conversation(conversation_id))


@app.post("/conversations/{conversation_id}/turns")
def send_conversation_turn(
    conversation_id: UUID, message: ConversationMessage, response: Response,
) -> ConversationTurn:
    response.headers["Cache-Control"] = "no-store"
    return study_response(lambda: submit_turn(conversation_id, message))


@app.post("/exams", status_code=201)
def create_exam(selection: ExamSelection) -> ExamPaper:
    """Generate and save a written practice paper."""
    return study_response(
        lambda: generate_paper(selection.subject, selection.paper, selection.chapter, model_step)
    )


@app.get("/exams/formats")
def exam_formats() -> dict[str, dict[int, dict[str, int | str]]]:
    """Provide the setup form with the current paper durations, counts and marks."""
    formats = {}
    for subject in SUBJECT_PATTERNS:
        formats[subject] = {}
        for paper in (1, 2):
            plan = paper_plan(subject, paper)
            optional = sum(slot.optional for slot in plan.slots)
            if optional:
                question_format = f"Answer {len(plan.slots) - optional + 1} of {len(plan.slots)} written questions"
            elif plan.slots[0].kind == "mcq":
                question_format = f"{len(plan.slots)} multiple-choice questions"
            elif plan.slots[0].kind == "short answer":
                question_format = f"{len(plan.slots)} short-answer questions"
            else:
                question_format = f"{len(plan.slots)} written questions"
            formats[subject][paper] = {
                "format": question_format,
                "duration_minutes": plan.duration_minutes,
                "marks": plan.max_marks,
            }
    return formats


@app.get("/exams/{exam_id}")
def get_exam(exam_id: UUID) -> ExamSession:
    """Resume a saved paper and retrieve any previously recorded grade."""
    return study_response(lambda: resume_exam(exam_id))


@app.post("/exams/{exam_id}/mark")
def grade_exam(exam_id: UUID, submission: ExamSubmission) -> ExamGrade:
    """Mark answers against the saved paper and rubric."""
    return study_response(lambda: mark_exam(exam_id, submission.answers, model_step))


Result = TypeVar("Result", bound=StudyResult | ExamGrade | ExamSession | Conversation | ConversationTurn)


def study_response(operation: Callable[[], Result]) -> Result:
    try:
        return operation()
    except ConversationNotFound as error:
        raise HTTPException(404, "Conversation not found.") from error
    except ConversationConflict as error:
        raise HTTPException(409, str(error)) from error
    except ExamNotFound as error:
        raise HTTPException(404, "Exam paper not found.") from error
    except ExamAlreadyMarked as error:
        raise HTTPException(409, "This paper already has a grade. Create a new exam to try again.") from error
    except QuizNotFound as error:
        raise HTTPException(404, "Quiz not found.") from error
    except QuizAlreadyMarked as error:
        raise HTTPException(409, "This quiz has already been marked. Start a new quiz.") from error
    except (StudyVerificationError, ExamVerificationError) as error:
        raise HTTPException(502, str(error)) from error
    except OpenAIError as error:
        if isinstance(error, APIStatusError) and error.status_code == 429:
            retry_after = error.response.headers.get("retry-after", "")
            headers = {"Retry-After": retry_after} if retry_after.isascii() and retry_after.isdecimal() else None
            message = "OpenAI is rate-limiting requests. Try again later."
            if headers and len(retry_after) <= 6:
                minutes = max(1, (int(retry_after) + 59) // 60)
                message = f"OpenAI is rate-limiting requests. Try again in about {minutes} minute(s)."
            raise HTTPException(429, message, headers=headers) from error
        raise HTTPException(502, openai_error_message(error)) from error
    except (RuntimeError, OSError) as error:
        logger.warning("Study service unavailable: %s", error)
        raise HTTPException(503, "The TeachMe search service is unavailable.") from error
    except ValueError as error:
        raise HTTPException(422, str(error)) from error
