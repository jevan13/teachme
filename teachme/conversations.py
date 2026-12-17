"""Store web chat transcripts and resume interrupted study turns."""

from uuid import UUID, uuid4, uuid5

from psycopg import Connection
from psycopg.types.json import Jsonb
from pydantic import BaseModel

from teachme.postgres_store import database
from teachme.study_models import (
    AutoStudyRequest,
    QuestionText,
    SearchScope,
    StudyResult,
)
from teachme.study_workflow import run_study


class ConversationNotFound(Exception):
    """The requested chat does not exist."""


class ConversationConflict(Exception):
    """The requested turn conflicts with the current chat state."""


class ConversationMessage(SearchScope):
    id: UUID
    question: QuestionText


class ConversationTurn(BaseModel):
    message: ConversationMessage
    result: StudyResult


class Conversation(BaseModel):
    id: UUID
    turns: list[ConversationTurn]
    pending: ConversationMessage | None = None


def create_conversation() -> Conversation:
    conversation_id = uuid4()
    with database() as connection:
        connection.execute("INSERT INTO teachme_conversations (id) VALUES (%s)", (conversation_id,))
    return Conversation(id=conversation_id, turns=[])


def require_conversation(connection: Connection, conversation_id: UUID) -> None:
    if not connection.execute(
        "SELECT id FROM teachme_conversations WHERE id = %s", (conversation_id,)
    ).fetchone():
        raise ConversationNotFound


def load_conversation(conversation_id: UUID) -> Conversation:
    with database() as connection:
        require_conversation(connection, conversation_id)
        rows = connection.execute(
            """
            SELECT message, result FROM teachme_conversation_turns
            WHERE conversation_id = %s AND NOT abandoned ORDER BY position
            """,
            (conversation_id,),
        ).fetchall()
    turns = []
    pending = None
    for message, result in rows:
        if result is None:
            pending = ConversationMessage.model_validate(message)
        else:
            turns.append(ConversationTurn(message=message, result=result))
    return Conversation(id=conversation_id, turns=turns, pending=pending)


def study_request(
    connection: Connection, conversation_id: UUID, message: ConversationMessage,
) -> AutoStudyRequest:
    # Keep the previous scope boundary and five-answer context window used by chat.
    rows = connection.execute(
        """
        WITH turns AS (
            SELECT position, message, result FROM teachme_conversation_turns
            WHERE conversation_id = %s AND result IS NOT NULL
        )
        SELECT message ->> 'question', result ->> 'answer' FROM turns
        WHERE result ->> 'supported' = 'true' AND position > COALESCE((
            SELECT max(position) FROM turns
            WHERE (message ->> 'collection') IS DISTINCT FROM %s
               OR (message ->> 'chapter') IS DISTINCT FROM %s
        ), 0)
        ORDER BY position DESC LIMIT 5
        """,
        (conversation_id, message.collection, message.chapter),
    ).fetchall()
    latest = connection.execute(
        """
        SELECT result ->> 'reason' FROM teachme_conversation_turns
        WHERE conversation_id = %s AND result IS NOT NULL ORDER BY position DESC LIMIT 1
        """,
        (conversation_id,),
    ).fetchone()
    quiz = connection.execute(
        """
        SELECT result ->> 'quiz_id' FROM teachme_conversation_turns
        WHERE conversation_id = %s AND result ? 'quiz_id' ORDER BY position DESC LIMIT 1
        """,
        (conversation_id,),
    ).fetchone()
    return AutoStudyRequest(
        action="auto",
        **message.model_dump(exclude={"id"}),
        history=[{"question": question, "answer": answer[:16000]} for question, answer in reversed(rows)],
        quiz_id=quiz[0] if quiz else None,
        awaiting_quiz_topic=bool(latest and latest[0] == "quiz_topic"),
        open_exam_workspace=True,
    )


def submit_turn(conversation_id: UUID, message: ConversationMessage) -> ConversationTurn:
    """Serialize turns within a chat and reuse the same run on an identical retry."""
    stored_message = message.model_dump(mode="json")
    with database(autocommit=True) as connection:
        # The session lock is released when the connection closes, including after a crash.
        # It spans the graph run without leaving a database transaction open.
        acquired = connection.execute(
            "SELECT pg_try_advisory_lock(hashtextextended(%s, 0))", (str(conversation_id),),
        ).fetchone()[0]
        if not acquired:
            raise ConversationConflict("This chat is still processing a message. Try again shortly.")

        with connection.transaction():
            require_conversation(connection, conversation_id)
            existing = connection.execute(
                """
                SELECT message, result, abandoned FROM teachme_conversation_turns
                WHERE conversation_id = %s AND id = %s
                """,
                (conversation_id, message.id),
            ).fetchone()
            if existing is not None:
                previous, result, abandoned = existing
                if previous != stored_message or abandoned:
                    raise ConversationConflict("This message was changed or replaced. Send it as a new message.")
                if result is not None:
                    return ConversationTurn(message=message, result=result)
            else:
                connection.execute(
                    """
                    UPDATE teachme_conversation_turns SET abandoned = true
                    WHERE conversation_id = %s AND result IS NULL AND NOT abandoned
                    """,
                    (conversation_id,),
                )
                connection.execute(
                    """
                    INSERT INTO teachme_conversation_turns (conversation_id, id, message)
                    VALUES (%s, %s, %s)
                    """,
                    (conversation_id, message.id, Jsonb(stored_message)),
                )
            request = study_request(connection, conversation_id, message)

        result = run_study(request, run_id=uuid5(conversation_id, str(message.id)))
        connection.execute(
            "UPDATE teachme_conversation_turns SET result = %s WHERE conversation_id = %s AND id = %s",
            (Jsonb(result.model_dump(mode="json")), conversation_id, message.id),
        )
        return ConversationTurn(message=message, result=result)
