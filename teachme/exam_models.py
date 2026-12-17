"""Public models for generated written papers and their marks."""

from typing import Annotated, Literal
from uuid import UUID

from pydantic import BaseModel, Field, StringConstraints


class ExamPart(BaseModel):
    id: str
    prompt: str
    marks: int
    kind: Literal["number", "expression", "text", "explanation"]


class PaperQuestion(BaseModel):
    number: int
    section: str
    kind: Literal["mcq", "short answer", "structured", "data based", "free response", "application"]
    marks: int
    prompt: str
    options: list[str]
    optional: bool
    parts: list[ExamPart] = Field(default_factory=list)


class ExamPaper(BaseModel):
    exam_id: UUID
    subject: str
    syllabus_code: str
    syllabus_url: str
    paper: int
    duration_minutes: int
    max_marks: int
    scope: str
    instructions: list[str]
    questions: list[PaperQuestion]


class ExamSelection(BaseModel):
    subject: str
    paper: Literal[1, 2]
    chapter: str | None = None


class ExamDefaults(BaseModel):
    exam_workspace: Literal[True] = True
    subject: str | None
    paper: Literal[1, 2]


class ExamSubjectNeeded(BaseModel):
    clarification: str
    reason: Literal["exam_subject"] = "exam_subject"
    paper: Literal[1, 2]


WrittenAnswer = Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=4000)]


PartID = Annotated[str, StringConstraints(pattern=r"^[a-z]$")]
PartAnswers = Annotated[dict[PartID, WrittenAnswer], Field(min_length=1, max_length=26)]
ExamAnswer = WrittenAnswer | PartAnswers


ExamAnswers = Annotated[dict[int, ExamAnswer], Field(min_length=1, max_length=40)]


class ExamSubmission(BaseModel):
    answers: ExamAnswers


class ExamQuestionMark(BaseModel):
    number: int
    marks: int
    max_marks: int
    feedback: list[str]
    model_answer: str
    citations: list[str]


class ExamGrade(BaseModel):
    exam_id: UUID
    marks: int
    max_marks: int
    questions: list[ExamQuestionMark]



class ExamSession(BaseModel):
    paper: ExamPaper
    grade: ExamGrade | None
    answers: dict[int, ExamAnswer]
