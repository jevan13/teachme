"""Serve TeachMe's existing catalogue, retrieval and exam workflows over MCP."""

from collections.abc import Iterator
from contextlib import contextmanager
from typing import Literal
from uuid import UUID

from mcp.server import MCPServer
from mcp.server.mcpserver.exceptions import ToolError
from mcp.types import ToolAnnotations
from openai import APIStatusError, OpenAIError
from pydantic import BaseModel

from teachme.answer import openai_error_message
from teachme.exam_formats import QuestionSlot, curriculum, paper_plan
from teachme.exam_models import ExamAnswers, ExamGrade, ExamPaper
from teachme.exam_papers import (
    ExamAlreadyMarked,
    ExamNotFound,
    ExamVerificationError,
    generate_paper,
)
from teachme.exam_papers import mark_exam as grade_saved_exam
from teachme.materials import (
    MaterialPassage,
    MaterialSearchResult,
    list_document_collections,
)
from teachme.postgres_store import PostgresRetriever
from teachme.query_rewriting import local_search_query
from teachme.study_models import (
    ChapterID,
    CollectionID,
    ExamRequest,
    QuestionText,
    QuizResult,
    ResultLimit,
    SearchMode,
)
from teachme.study_workflow import StudyVerificationError, model_step, run_study

server = MCPServer(
    "TeachMe",
    log_level="WARNING",
    instructions=(
        "Use a collection ID from list_subjects for searches and chapter lookups. "
        "Use a syllabus subject ID such as physics or a-math for exam tools. "
        "Generate and mark exams only when requested. Generation saves a new paper and marking saves a grade."
    ),
)
READ_ONLY = ToolAnnotations(read_only_hint=True)
CREATE_RECORD = ToolAnnotations(read_only_hint=False, destructive_hint=False, idempotent_hint=False)
SAVE_GRADE = ToolAnnotations(read_only_hint=False, destructive_hint=False, idempotent_hint=True)
ExamSubject = Literal["a-math", "e-math", "physics", "chemistry", "biology"]
PaperNumber = Literal[1, 2]


class SubjectSummary(BaseModel):
    collection: str
    name: str
    chapter_count: int


class SubjectList(BaseModel):
    subjects: list[SubjectSummary]


class ChapterSummary(BaseModel):
    code: str
    title: str


class ChapterList(BaseModel):
    collection: str
    chapters: list[ChapterSummary]


class ExamFormat(BaseModel):
    subject: str
    paper: int
    description: str
    duration_minutes: int
    max_marks: int
    instructions: tuple[str, ...]
    questions: tuple[QuestionSlot, ...]


@contextmanager
def tool_errors() -> Iterator[None]:
    """Turn expected application errors into actionable MCP tool results."""
    try:
        yield
    except ExamNotFound as error:
        raise ToolError("Exam paper not found. Use the ID returned by generate_exam.") from error
    except ExamAlreadyMarked as error:
        raise ToolError("This paper already has a grade for a different submission.") from error
    except (ValueError, StudyVerificationError, ExamVerificationError) as error:
        raise ToolError(str(error)) from error
    except OpenAIError as error:
        if isinstance(error, APIStatusError) and error.status_code == 429:
            raise ToolError("OpenAI rate-limited the request. Try again later.") from error
        raise ToolError(openai_error_message(error)) from error
    except (RuntimeError, OSError) as error:
        raise ToolError("The TeachMe service is unavailable. Check PostgreSQL and local model setup.") from error


@server.tool(annotations=READ_ONLY)
def search_materials(
    query: QuestionText,
    collection: CollectionID | None = None,
    chapter: ChapterID | None = None,
    top_k: ResultLimit = 3,
    mode: SearchMode = "hybrid",
    rerank: bool = False,
    search_query: QuestionText | None = None,
) -> MaterialSearchResult:
    """Search indexed notes and return evidence with its source, page, and score."""
    with tool_errors():
        retriever = PostgresRetriever(collection, chapter, mode=mode, rerank=rerank)
        normalized = local_search_query(query)
        hits = retriever.search(query, top_k, search_query=search_query or (normalized if normalized != query else None))
        return MaterialSearchResult(passages=[MaterialPassage.model_validate(hit) for hit in hits])


@server.tool(annotations=READ_ONLY)
def list_subjects() -> SubjectList:
    """List searchable subject collections and published PDFs with their collection IDs."""
    with tool_errors():
        return SubjectList(subjects=[
            SubjectSummary(collection=item.id, name=item.label, chapter_count=len(item.chapters))
            for item in list_document_collections()
        ])


@server.tool(annotations=READ_ONLY)
def list_chapters(collection: CollectionID) -> ChapterList:
    """List the indexed chapter codes and titles for one collection."""
    with tool_errors():
        subject = next((item for item in list_document_collections() if item.id == collection), None)
        if subject is None:
            raise ValueError(f"Unknown collection {collection!r}. Use list_subjects to find its ID.")
        return ChapterList(collection=collection, chapters=[
            ChapterSummary(code=code, title=subject.chapter_titles.get(code, f"Chapter {code}"))
            for code in subject.chapters
        ])


@server.tool(annotations=READ_ONLY)
def get_exam_format(subject: ExamSubject, paper: PaperNumber) -> ExamFormat:
    """Show the duration, marks, section choices and question types for a practice paper."""
    plan = paper_plan(subject, paper)
    return ExamFormat(
        subject=curriculum()[subject]["name"], paper=paper, description=plan.description,
        duration_minutes=plan.duration_minutes, max_marks=plan.max_marks,
        instructions=plan.instructions, questions=plan.slots,
    )


@server.tool(annotations=CREATE_RECORD)
def generate_practice_quiz(
    topic: QuestionText,
    collection: CollectionID | None = None,
    chapter: ChapterID | None = None,
    top_k: ResultLimit = 6,
    mode: SearchMode = "hybrid",
    rerank: bool = False,
) -> QuizResult:
    """Generate and save a verified practice question and return its public quiz ID and marks."""
    with tool_errors():
        result = run_study(ExamRequest(
            action="start_quiz", topic=topic, collection=collection, chapter=chapter,
            top_k=top_k, mode=mode, rerank=rerank,
        ))
        if not isinstance(result, QuizResult):
            raise RuntimeError("Quiz workflow did not produce a quiz.")
        return result


@server.tool(annotations=CREATE_RECORD)
def generate_exam(
    subject: ExamSubject, paper: PaperNumber, chapter: ChapterID | None = None,
) -> ExamPaper:
    """Generate and save a practice paper. Omit chapter to use local whole-subject generation."""
    with tool_errors():
        return generate_paper(subject, paper, chapter, model_step)


@server.tool(annotations=SAVE_GRADE)
def mark_exam(exam_id: UUID, answers: ExamAnswers) -> ExamGrade:
    """Save a grade for an exam. Supply option letters for MCQs and part objects for structured questions."""
    with tool_errors():
        return grade_saved_exam(exam_id, answers, model_step)


if __name__ == "__main__":
    server.run(transport="stdio")
