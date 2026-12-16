"""Run LangGraph with durable, per-turn checkpoints."""

from collections.abc import Iterator
from contextlib import contextmanager

from langgraph.checkpoint.postgres import PostgresSaver
from langgraph.checkpoint.serde.jsonplus import JsonPlusSerializer
from langgraph.graph import StateGraph
from psycopg.rows import dict_row

from teachme.postgres_store import database

# Only application DTOs stored directly in graph state need explicit permission.
CHECKPOINT_TYPES = [
    ("teachme.answer", "AnswerResult"),
    ("uuid", "UUID"),
    *[
        ("teachme.study_models", name)
        for name in (
            "AutoStudyRequest", "TutorRequest", "ExamRequest", "MarkRequest", "QuizDraft",
            "StoredQuiz", "MarkDraft", "QuizResult", "MarkResult", "ClarificationResult",
        )
    ],
    *[
        ("teachme.exam_models", name)
        for name in ("ExamPaper", "ExamDefaults", "ExamSelection", "ExamSubjectNeeded")
    ],
]


@contextmanager
def checkpoint_saver() -> Iterator[PostgresSaver]:
    with database(autocommit=True) as connection:
        connection.row_factory = dict_row
        serializer = JsonPlusSerializer(allowed_msgpack_modules=CHECKPOINT_TYPES)
        yield PostgresSaver(connection, serde=serializer)


def run_checkpointed(builder: StateGraph, thread_id: str, inputs: dict, *, context=None) -> dict:
    """Return a completed result or resume the same graph execution after a failure."""
    config = {"configurable": {"thread_id": thread_id}}
    with checkpoint_saver() as saver:
        graph = builder.compile(checkpointer=saver)
        snapshot = graph.get_state(config)
        if snapshot.values and not snapshot.next:
            return snapshot.values
        initial = None if snapshot.config.get("configurable", {}).get("checkpoint_id") else inputs
        return graph.invoke(initial, config, context=context, durability="sync")
