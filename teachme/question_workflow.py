"""Run TeachMe's question-answering steps as a LangGraph workflow."""

from collections.abc import Callable
from contextlib import ExitStack
from dataclasses import dataclass, field
from typing import Literal, NotRequired, TypedDict

from langgraph.graph import END, START, StateGraph
from langgraph.runtime import Runtime
from openai import OpenAI

from teachme.answer import (
    DEFAULT_MODEL,
    AnswerResult,
    abstained_answer,
    create_client,
    generate_answer_result,
)
from teachme.checkpointing import run_checkpointed
from teachme.local_model import local_client, local_tutor_model
from teachme.observability import traced_step, update_observation
from teachme.prompting import ConversationTurn, build_prompt, retrieve_passages
from teachme.query_rewriting import power_rule_query, resolve_follow_up, rewrite_query, standalone_comparison
from teachme.question_trace import record_context
from teachme.vector_search import SearchHit
from teachme.vector_store import PassageRetriever


class QuestionState(TypedDict):
    question: str
    top_k: int
    history: list[ConversationTurn]
    rewrite: bool
    hint_only: bool
    scope_hint: NotRequired[str | None]
    rewrite_attempted: NotRequired[bool]
    retrieval_expanded: NotRequired[bool]
    search_query: NotRequired[str | None]
    resolved_question: NotRequired[str]
    priority_passage: NotRequired[SearchHit]
    passages: NotRequired[list[SearchHit]]
    result: NotRequired[AnswerResult]


@dataclass
class QuestionContext:
    retriever: PassageRetriever
    resources: ExitStack
    starter_passages: Callable[[], list[SearchHit]] | None = None
    local_model: str | None = None
    _client: OpenAI | None = field(default=None, init=False)

    def client(self) -> OpenAI:
        if self._client is None:
            self._client = self.resources.enter_context(local_client() if self.local_model else create_client())
        return self._client


def model_search_query(state: QuestionState, runtime: Runtime[QuestionContext]) -> str:
    context = runtime.context
    return rewrite_query(
        state["question"], context.client(), context.local_model or DEFAULT_MODEL,
        history=state["history"], scope_hint=state.get("scope_hint"),
        local=bool(context.local_model),
    )


@traced_step("query-rewriting")
def prepare_query(state: QuestionState, runtime: Runtime[QuestionContext]) -> dict:
    if query := power_rule_query(state["question"]):
        update_observation(output={"method": "power-rule"})
        return {"search_query": query}
    if standalone_comparison(state["question"]):
        update_observation(output={"method": "standalone-comparison"})
        return {"search_query": None, "rewrite_attempted": True}
    if state["history"]:
        context = runtime.context
        resolved = resolve_follow_up(
            state["question"], context.client(), context.local_model or DEFAULT_MODEL,
            history=state["history"], scope_hint=state.get("scope_hint"), local=bool(context.local_model),
        )
        update_observation(output={
            "method": "resolve-follow-up", "resolved": resolved.resolved_question != state["question"],
        })
        return {
            "resolved_question": resolved.resolved_question,
            "search_query": resolved.search_query,
            "rewrite_attempted": True,
        }
    if state["rewrite"]:
        update_observation(output={"method": "model-requested"})
        return {"search_query": model_search_query(state, runtime), "rewrite_attempted": True}
    update_observation(output={"method": "original-question"})
    return {"search_query": None}


@traced_step("retry-retrieval")
def retry_query(state: QuestionState, runtime: Runtime[QuestionContext]) -> dict:
    update_observation(output={"reason": "answer-not-supported"})
    query = state.get("search_query")
    if not state.get("rewrite_attempted") and not power_rule_query(state["question"]):
        query = model_search_query(state, runtime)
    return {"search_query": query, "rewrite_attempted": True, "retrieval_expanded": True}


def passage_key(hit: SearchHit) -> tuple[str, int | None, str]:
    return hit["source"], hit["page"], hit["text"]


@traced_step("retrieve-context", "retriever")
def retrieve(
    state: QuestionState, runtime: Runtime[QuestionContext]
) -> dict[str, list[SearchHit]]:
    limit = state["top_k"]
    if state.get("retrieval_expanded"):
        limit = min(20, max(limit * 2, 8))
    passages = retrieve_passages(
        runtime.context.retriever,
        state.get("resolved_question", state["question"]),
        limit,
        state["search_query"],
        history=state["history"],
    )
    retrieved = len(passages)
    expanded = state.get("retrieval_expanded", False)
    if expanded and runtime.context.starter_passages:
        passages = [*runtime.context.starter_passages(), *passages]
    if priority := state.get("priority_passage"):
        other_passages = [hit for hit in passages if passage_key(hit) != passage_key(priority)]
        passages = [priority, *other_passages[:limit - 1]]
    if previous := state.get("passages"):
        previous_ids = {passage_key(hit) for hit in previous}
        if not any(passage_key(hit) not in previous_ids for hit in passages):
            # The expanded query can return the same evidence. Avoid paying for an identical prompt.
            update_observation(output={
                "found": retrieved, "selected": 0, "expanded": expanded, "duplicate_context": True,
            })
            return {"passages": []}
        ordered = {}
        for hit in [*passages[:state["top_k"]], *previous, *passages[state["top_k"]:]]:
            ordered.setdefault(passage_key(hit), hit)
        passages = list(ordered.values())[:limit]
    update_observation(output={"found": retrieved, "selected": len(passages), "expanded": expanded})
    return {"passages": passages}


def route_on_passages(state: QuestionState) -> Literal["answer", "insufficient_evidence"]:
    return "answer" if state["passages"] else "insufficient_evidence"


@traced_step("answer-and-verify")
def answer(
    state: QuestionState, runtime: Runtime[QuestionContext]
) -> dict[str, AnswerResult]:
    question = state.get("resolved_question", state["question"])
    use_history = state["hint_only"] or (question == state["question"] and not standalone_comparison(question))
    history = state["history"] if use_history else ()
    prompt = build_prompt(question, state["passages"], history=history, hint_only=state["hint_only"])
    record_context("prompt", None, state["passages"])
    context = runtime.context
    result = generate_answer_result(
        prompt, context.client(), context.local_model or DEFAULT_MODEL, local=bool(context.local_model),
        hint_only=state["hint_only"],
    )
    update_observation(output={
        "passages_in_prompt": len(state["passages"]),
        "supported": result.supported,
        "citations": len(result.citations),
    })
    return {"result": result}


def route_after_answer(state: QuestionState) -> Literal["retry_query", "finished"]:
    if not state["result"].supported and not state.get("retrieval_expanded"):
        return "retry_query"
    return "finished"


def insufficient_evidence(_state: QuestionState) -> dict[str, AnswerResult]:
    return {"result": abstained_answer()}


question_builder = (
    StateGraph(QuestionState, context_schema=QuestionContext)
    .add_node("prepare_query", prepare_query)
    .add_node("retrieve", retrieve)
    .add_node("answer", answer)
    .add_node("retry_query", retry_query)
    .add_node("insufficient_evidence", insufficient_evidence)
    .add_edge(START, "prepare_query")
    .add_edge("prepare_query", "retrieve")
    .add_conditional_edges("retrieve", route_on_passages)
    .add_conditional_edges("answer", route_after_answer, {"retry_query": "retry_query", "finished": END})
    .add_edge("retry_query", "retrieve")
    .add_edge("insufficient_evidence", END)
)
question_graph = question_builder.compile()


def run_question(
    retriever: PassageRetriever,
    question: str,
    top_k: int,
    *,
    history: list[ConversationTurn],
    rewrite: bool,
    hint_only: bool = False,
    scope_hint: str | None = None,
    priority_passage: SearchHit | None = None,
    starter_passages: Callable[[], list[SearchHit]] | None = None,
    checkpoint_id: str | None = None,
) -> AnswerResult:
    """Run the graph with dependencies scoped to a single question."""
    inputs = QuestionState(
        question=question, top_k=top_k, history=history, rewrite=rewrite, hint_only=hint_only,
        scope_hint=scope_hint,
    )
    if priority_passage is not None:
        inputs["priority_passage"] = priority_passage
    with ExitStack() as resources:
        context = QuestionContext(retriever, resources, starter_passages, local_model=local_tutor_model())
        if checkpoint_id is not None:
            return run_checkpointed(question_builder, checkpoint_id, inputs, context=context)["result"]
        return question_graph.invoke(inputs, context=context)["result"]
