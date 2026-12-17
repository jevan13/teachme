"""Request and response types for the TeachMe study workflow."""

from typing import Annotated, Literal
from uuid import UUID

from pydantic import BaseModel, Field, StringConstraints

from teachme.answer import AnswerResult, SupportingExcerpt
from teachme.exam_models import ExamDefaults, ExamPaper, ExamSubjectNeeded

NonemptyText = Annotated[str, StringConstraints(strip_whitespace=True, min_length=1)]
QuestionText = Annotated[NonemptyText, Field(max_length=4000)]


CollectionID = Annotated[NonemptyText, Field(max_length=240)]
ChapterID = Annotated[NonemptyText, Field(max_length=80)]
SearchMode = Literal["semantic", "keyword", "hybrid"]
ResultLimit = Annotated[int, Field(ge=1, le=20)]


class SearchScope(BaseModel):
    collection: CollectionID | None = None
    chapter: ChapterID | None = None
    mode: SearchMode = "hybrid"
    top_k: ResultLimit = 3
    rerank: bool = False


class HistoryEntry(BaseModel):
    question: QuestionText
    answer: Annotated[NonemptyText, Field(max_length=16000)]


class QuestionRequest(SearchScope):
    question: QuestionText
    rewrite: bool = False
    history: Annotated[list[HistoryEntry], Field(max_length=5)] = Field(default_factory=list)


class TutorRequest(QuestionRequest):
    action: Literal["ask"]
    quiz_id: UUID | None = None


class AutoStudyRequest(QuestionRequest):
    action: Literal["auto"]
    quiz_id: UUID | None = None
    awaiting_quiz_topic: bool = False
    pending_exam_paper: Literal[1, 2] | None = None
    open_exam_workspace: bool = False


class RouteDecision(BaseModel):
    intent: Literal["ask", "start_quiz", "hint", "clarify"]
    topic: str | None


class ClarificationResult(BaseModel):
    clarification: str
    reason: Literal["quiz_topic", "active_quiz", "request"]


class ExamRequest(SearchScope):
    action: Literal["start_quiz"]
    topic: QuestionText
    top_k: Annotated[int, Field(ge=1, le=20)] = 6


class MarkRequest(BaseModel):
    action: Literal["submit_answer"]
    quiz_id: UUID
    submission: QuestionText


StudyRequest = TutorRequest | ExamRequest | MarkRequest | AutoStudyRequest


class Criterion(BaseModel):
    description: str
    marks: int


class QuizDraft(BaseModel):
    question: str
    model_answer: str
    criteria: list[Criterion]
    evidence: list[SupportingExcerpt]


class StoredQuiz(BaseModel):
    draft: QuizDraft
    citations: list[str]
    practice_kind: Literal["average_velocity"] | None = None


class QuizResult(BaseModel):
    quiz_id: UUID
    question: str
    max_marks: int


class AwardDraft(BaseModel):
    criterion_number: int
    marks: int
    feedback: str
    submission_quote: str


class MarkDraft(BaseModel):
    awards: list[AwardDraft]


class VerificationDecision(BaseModel):
    approved: bool


class QuizVerification(VerificationDecision):
    reason: str


class CriterionFeedback(BaseModel):
    criterion: str
    marks: int
    max_marks: int
    feedback: str


class MarkResult(BaseModel):
    quiz_id: UUID
    marks: int
    max_marks: int
    criteria: list[CriterionFeedback]
    model_answer: str
    citations: list[str]


StudyResult = AnswerResult | QuizResult | MarkResult | ClarificationResult | ExamPaper | ExamSubjectNeeded | ExamDefaults
