"""Run TeachMe's question-answering steps as a LangGraph workflow."""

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
from teachme.prompting import ConversationTurn, build_prompt, retrieve_passages
from teachme.query_rewriting import rewrite_query
from teachme.vector_search import SearchHit
from teachme.vector_store import PassageRetriever


class QuestionState(TypedDict):
    question: str
    top_k: int
    history: list[ConversationTurn]
    rewrite: bool
    hint_only: bool
    search_query: NotRequired[str | None]
    passages: NotRequired[list[SearchHit]]
    result: NotRequired[AnswerResult]


@dataclass
class QuestionContext:
    retriever: PassageRetriever
    resources: ExitStack
    _client: OpenAI | None = field(default=None, init=False)

    def client(self) -> OpenAI:
        if self._client is None:
            self._client = self.resources.enter_context(create_client())
        return self._client


def prepare_query(
    state: QuestionState, runtime: Runtime[QuestionContext]
) -> dict[str, str | None]:
    query = None
    if state["rewrite"] or state["history"]:
        query = rewrite_query(
            state["question"],
            runtime.context.client(),
            DEFAULT_MODEL,
            history=state["history"],
        )
    return {"search_query": query}


def retrieve(
    state: QuestionState, runtime: Runtime[QuestionContext]
) -> dict[str, list[SearchHit]]:
    passages = retrieve_passages(
        runtime.context.retriever,
        state["question"],
        state["top_k"],
        state["search_query"],
        history=state["history"],
    )
    return {"passages": passages}


def route_on_passages(state: QuestionState) -> Literal["answer", "insufficient_evidence"]:
    return "answer" if state["passages"] else "insufficient_evidence"


def answer(
    state: QuestionState, runtime: Runtime[QuestionContext]
) -> dict[str, AnswerResult]:
    prompt = build_prompt(state["question"], state["passages"], history=state["history"])
    if state["hint_only"]:
        prompt["instructions"] += (
            " Give a hint that helps the student start the current practice question. "
            "Leave the final answer and completed calculation for the student."
        )
    return {"result": generate_answer_result(prompt, runtime.context.client())}


def insufficient_evidence(_state: QuestionState) -> dict[str, AnswerResult]:
    return {"result": abstained_answer()}


question_builder = (
    StateGraph(QuestionState, context_schema=QuestionContext)
    .add_node("prepare_query", prepare_query)
    .add_node("retrieve", retrieve)
    .add_node("answer", answer)
    .add_node("insufficient_evidence", insufficient_evidence)
    .add_edge(START, "prepare_query")
    .add_edge("prepare_query", "retrieve")
    .add_conditional_edges("retrieve", route_on_passages)
    .add_edge("answer", END)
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
    checkpoint_id: str | None = None,
) -> AnswerResult:
    """Run the graph with dependencies scoped to a single question."""
    inputs = QuestionState(
        question=question, top_k=top_k, history=history, rewrite=rewrite, hint_only=hint_only,
    )
    with ExitStack() as resources:
        context = QuestionContext(retriever, resources)
        if checkpoint_id is not None:
            return run_checkpointed(question_builder, checkpoint_id, inputs, context=context)["result"]
        return question_graph.invoke(inputs, context=context)["result"]
