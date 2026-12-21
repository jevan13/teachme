"""Collect optional evaluation traces without adding data to graph checkpoints."""

from collections.abc import Iterator, Sequence
from contextlib import contextmanager
from contextvars import ContextVar
from typing import Literal, NotRequired, TypedDict

from teachme.vector_search import SearchHit


class TraceEvent(TypedDict):
    stage: Literal["retrieval", "prompt", "direct_answer"]
    query: str | None
    passages: list[SearchHit]
    citations: NotRequired[list[dict]]


_trace: ContextVar[list[TraceEvent] | None] = ContextVar("question_trace", default=None)


@contextmanager
def trace_question() -> Iterator[list[TraceEvent]]:
    events: list[TraceEvent] = []
    token = _trace.set(events)
    try:
        yield events
    finally:
        _trace.reset(token)


def record_context(
    stage: Literal["retrieval", "prompt", "direct_answer"],
    query: str | None,
    passages: Sequence[SearchHit],
) -> None:
    if (events := _trace.get()) is not None:
        events.append({"stage": stage, "query": query, "passages": [hit.copy() for hit in passages]})


def record_citations(citations: list[dict]) -> None:
    if (events := _trace.get()) and events[-1]["stage"] in ("prompt", "direct_answer"):
        events[-1]["citations"] = citations
