"""Persist private quiz rubrics and completed submissions in PostgreSQL."""

from uuid import UUID, uuid4

from psycopg.types.json import Jsonb

from teachme.postgres_store import database
from teachme.study_models import MarkResult, QuizResult, StoredQuiz


class QuizNotFound(Exception):
    """The supplied quiz ID does not exist."""


class QuizAlreadyMarked(Exception):
    """The quiz has already been graded for a different submission."""


def save_quiz(quiz: StoredQuiz, *, quiz_id: UUID | None = None) -> UUID:
    quiz_id = quiz_id or uuid4()
    with database() as connection:
        connection.execute(
            "INSERT INTO teachme_quizzes (id, quiz) VALUES (%s, %s) ON CONFLICT (id) DO NOTHING",
            (quiz_id, Jsonb(quiz.model_dump(mode="json"))),
        )
    return quiz_id


def saved_quiz_result(quiz_id: UUID) -> QuizResult | None:
    """Recover a verified quiz if execution stopped after saving it."""
    with database() as connection:
        row = connection.execute("SELECT quiz FROM teachme_quizzes WHERE id = %s", (quiz_id,)).fetchone()
    if row is None:
        return None
    draft = StoredQuiz.model_validate(row[0]).draft
    return QuizResult(quiz_id=quiz_id, question=draft.question.strip(), max_marks=sum(item.marks for item in draft.criteria))


def load_quiz_context(quiz_id: UUID) -> tuple[str, str | None, list[str]]:
    """Read quiz context without loading its answer key."""
    with database() as connection:
        row = connection.execute(
            """
            SELECT quiz #>> '{draft,question}', quiz ->> 'practice_kind', quiz -> 'citations'
            FROM teachme_quizzes WHERE id = %s
            """,
            (quiz_id,),
        ).fetchone()
    if row is None:
        raise QuizNotFound
    return row


def load_attempt(quiz_id: UUID, submission: str) -> tuple[StoredQuiz, MarkResult | None]:
    with database() as connection:
        row = connection.execute(
            "SELECT quiz, submission, result FROM teachme_quizzes WHERE id = %s",
            (quiz_id,),
        ).fetchone()
    if row is None:
        raise QuizNotFound
    quiz, saved_submission, result = row
    if result is not None and saved_submission != submission:
        raise QuizAlreadyMarked
    return StoredQuiz.model_validate(quiz), MarkResult.model_validate(result) if result else None


def save_marks(quiz_id: UUID, submission: str, result: MarkResult) -> MarkResult:
    """Persist one grade while returning the stored result for identical retries."""
    with database() as connection:
        saved = connection.execute(
            """
            UPDATE teachme_quizzes
            SET submission = %s, result = %s
            WHERE id = %s AND result IS NULL
            RETURNING id
            """,
            (submission, Jsonb(result.model_dump(mode="json")), quiz_id),
        ).fetchone()
        if saved:
            return result
    _, existing = load_attempt(quiz_id, submission)
    if existing is None:
        raise RuntimeError("Quiz grade could not be saved.")
    return existing
