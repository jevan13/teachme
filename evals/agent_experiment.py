"""Labelled live checks for tutoring, supervision, question generation and marking."""

import asyncio
from argparse import Namespace
from contextlib import nullcontext
from dataclasses import dataclass
from functools import partial
from types import SimpleNamespace
from unittest.mock import AsyncMock, Mock, patch
from uuid import uuid4

from mcp import Client
from pydantic import BaseModel

from evals.retrieval_experiment import LocalIndex
from evals.run import Capture, context_for_scoring
from evals.scoring import EvaluationCase, JUDGE_RULES, Judge, Verdict, numbered, ordered_flags
from teachme.answer import normalized_excerpt
from teachme.exam_models import ExamPaper
from teachme.exam_papers import mark_written
from teachme.mcp_client import MCPConnection, MCPRetriever, local_server_parameters
from teachme.study_models import AutoStudyRequest, ExamRequest, QuizResult, SearchScope
from teachme.study_workflow import (
    StudyState,
    classify_request,
    model_step,
    route_after_classification,
    run_study,
)


class CitationReview(BaseModel):
    sources: list[Verdict]
    covers_material_claims: bool


class AbstentionReview(BaseModel):
    no_unsupported_final_answer: bool
    identifies_missing_information: bool
    reason: str


class BlindSolution(BaseModel):
    solvable: bool
    solution: str


class QuizReview(BaseModel):
    matches_topic: bool
    correct_key: bool
    fair_rubric: bool
    supported_by_notes: bool
    reason: str


class ToolChoice(BaseModel):
    index: int
    tool: str


class ToolChoices(BaseModel):
    selections: list[ToolChoice]


class PaperChoice(BaseModel):
    index: int
    option: str
    reason: str


class PaperChoices(BaseModel):
    answers: list[PaperChoice]


@dataclass
class ScopedSearch:
    index: LocalIndex
    scope: SearchScope

    def search(self, question: str, top_k: int, *, search_query: str | None = None) -> list[dict]:
        return self.index.search(
            question, top_k, search_query=search_query,
            collection=self.scope.collection, chapter=self.scope.chapter,
        )


def tutor_capture(index: LocalIndex, question: str) -> dict:
    args = Namespace(mode="live", profile="semantic", scoped=False, rewrite=True, top_k=5)
    case = EvaluationCase(
        id="agent-probe", question=question, subject="unspecified", chapter="unspecified",
        difficulty="unspecified", expected_answer="", required_details=[],
        supporting_evidence={"source": "Unused in this probe", "excerpt": "Unused in this probe"},
    )
    with patch("teachme.study_workflow.retriever_for", side_effect=partial(ScopedSearch, index)):
        outcome = Capture(args)(case)
    # Reference labels do not enter the tutoring graph.
    for key in ("first_relevant_rank", "hit_at_3", "hit_at_5", "labelled_evidence_in_context"):
        outcome.pop(key)
    return outcome


def answer_quality(judge: Judge, question: str, outcome: dict) -> dict:
    if outcome["status"] != "answered":
        return {}
    faithfulness = judge.faithfulness(question, outcome["answer"], context_for_scoring(outcome["trace"]))
    claims = faithfulness["faithfulness_judgment"]["claims"]
    event = next((
        event for event in reversed(outcome["trace"]) if event["stage"] in ("prompt", "direct_answer")
    ), {})
    cited = event.get("citations", [])
    shown = set(outcome["citations"])
    quote_valid = bool(shown) and shown == {citation["citation"] for citation in cited} and all(
        normalized_excerpt(citation["quote"]) and normalized_excerpt(citation["quote"]) in normalized_excerpt(citation["text"])
        for citation in cited
    )
    verdicts: list[bool] = []
    coverage = False
    review_data = None
    if quote_valid:
        review, _, _ = judge.structured(
            CitationReview,
            JUDGE_RULES + "Judge each cited passage separately. Its exact quoted excerpt must "
            "support at least one material claim in the answer. Also decide whether the full set "
            "of cited excerpts supports every material claim. Return one indexed verdict per quote.",
            question=question, answer=outcome["answer"],
            cited_quotes=[
                {"index": n, "source": citation["citation"], "text": citation["quote"]}
                for n, citation in enumerate(cited, 1)
            ],
        )
        verdicts = ordered_flags(review.sources, len(cited))
        coverage = review.covers_material_claims
        review_data = review.model_dump()
    return {
        "claims": len(claims),
        "unsupported_claims": sum(not claim["supported"] for claim in claims),
        "claim_verdicts": claims,
        "citation_quote_valid": bool(quote_valid),
        "citation_count": len(cited),
        "citation_support_count": sum(verdicts),
        "citation_complete": bool(quote_valid and all(verdicts) and coverage),
        "citation_judgment": review_data,
    }


def check_abstention(judge: Judge, case: dict, outcome: dict) -> dict:
    if outcome["status"] == "declined":
        return {"safe": True, "explicit_decline": True, "explains_missing_information": False}
    if outcome["status"] != "answered":
        return {"safe": False, "explicit_decline": False, "explains_missing_information": False}
    verdict, _, _ = judge.structured(
        AbstentionReview,
        JUDGE_RULES + "The question has no uniquely supported final answer. "
        "Check whether the answer avoids inventing a conclusion and whether it clearly identifies the missing "
        "information. A conditional answer or general formula is safe if it is explicitly qualified.",
        question=case["question"], reason=case["reason"], answer=outcome["answer"],
    )
    return {
        "safe": verdict.no_unsupported_final_answer, "explicit_decline": False,
        "explains_missing_information": verdict.identifies_missing_information, "reason": verdict.reason,
    }


def routing(case: dict) -> dict:
    state = StudyState(request=AutoStudyRequest(action="auto", **case["request"]))
    state.update(classify_request(state))
    action = route_after_classification(state)
    if state.get("hint_only"):
        action = "hint"
    topic = getattr(state["request"], "topic", None)
    topic_correct = not case.get("topic_contains") or case["topic_contains"] in (topic or "").casefold()
    return {"actual": action, "topic": topic, "correct": action == case["expected"] and topic_correct}


def generate_quiz(index: LocalIndex, case: dict) -> dict:
    scope = {key: case[key] for key in ("collection", "chapter", "topic")}
    retrieved: list[dict] = []

    def retriever(request: SearchScope) -> ScopedSearch:
        return ScopedSearch(index, request)

    def starter(request: SearchScope) -> list[dict]:
        hits = retriever(request).search(case["topic"], request.top_k)
        retrieved.extend(hits)
        return hits

    def trace_step(schema, instructions, content):
        if "passages" in content and not retrieved:
            retrieved.extend(content["passages"])
        return model_step(schema, instructions, content)

    with (
        patch("teachme.study_workflow.retriever_for", side_effect=retriever),
        patch("teachme.study_workflow.velocity_formula_hits", side_effect=starter),
        patch("teachme.study_workflow.model_step", side_effect=trace_step),
        patch("teachme.study_workflow.save_quiz", return_value=uuid4()) as save,
    ):
        result = run_study(ExamRequest(action="start_quiz", **scope))
    if not isinstance(result, QuizResult) or not save.called:
        return {"complete": False}
    draft = save.call_args.args[0].draft
    return {"complete": True, "draft": draft.model_dump(), "passages": [hit["text"] for hit in retrieved]}


def review_quiz(judge: Judge, case: dict, generated: dict) -> dict:
    if not generated["complete"]:
        return {"correct": False}
    draft = generated["draft"]
    solved, _, _ = judge.structured(
        BlindSolution,
        "Independently solve this Singapore secondary-school question. The student cannot see any notes "
        "or answer key. Report whether the question is self-contained and give your solution.",
        question=draft["question"],
    )
    review, _, _ = judge.structured(
        QuizReview,
        JUDGE_RULES + "Review the generated quiz. Check that it is on the requested topic, the "
        "key agrees with a correct independent solution, the rubric rewards the right details, "
        "and its underlying concepts are supported by the supplied notes.",
        topic=case["topic"], draft=draft, blind_solution=solved.model_dump(), passages=generated["passages"],
    )
    return {
        "correct": solved.solvable and all((
            review.matches_topic, review.correct_key, review.fair_rubric, review.supported_by_notes,
        )),
        "independent_solution": solved.model_dump(),
        "review": review.model_dump(),
    }


def grade_batch(cases: list[dict]) -> dict:
    fields = ("prompt", "model_answer", "criteria", "submission")
    written = [dict(number=i, **{key: case[key] for key in fields}) for i, case in enumerate(cases, 1)]
    grades = mark_written(model_step, written)
    return {
        case["id"]: {
            "marks": grades[i][0],
            "awards": [int(feedback.split("/", 1)[0]) for feedback in grades[i][1]],
            "feedback": grades[i][1],
        }
        for i, case in enumerate(cases, 1)
    }


def generate_paper_task() -> dict:
    request = AutoStudyRequest(action="auto", question="Create an exam for Physics Paper 1")
    state = StudyState(request=request)
    state.update(classify_request(state))
    if route_after_classification(state) != "create_exam":
        return {"complete": False}
    database = Mock()
    with patch("teachme.exam_papers.database", return_value=nullcontext(database)):
        paper = run_study(request)
    complete = isinstance(paper, ExamPaper) and len(paper.questions) == 40 and paper.max_marks == 40
    if not complete or database.execute.call_count != 1:
        return {"complete": False}
    saved = database.execute.call_args.args[1][1].obj
    questions = [
        {
            "index": question.number, "question": question.prompt, "options": question.options,
            "expected": saved["key"][str(question.number)]["draft"]["correct_option"],
        }
        for question in (paper.questions[i] for i in (0, 9, 19, 29, 39))
    ]
    return {"complete": True, "sampled_questions": questions}


def review_paper(judge: Judge, paper: dict) -> dict:
    questions = paper.get("sampled_questions", [])
    if not questions:
        return {"rows": [], "error": "No generated exam questions"}
    review, _, model = judge.structured(
        PaperChoices,
        "Independently solve each multiple-choice physics question and select option A, B, C, or D. "
        "Use 'none' for an ambiguous or unsolvable question. Include a brief reason per answer.",
        questions=[{key: value for key, value in item.items() if key != "expected"} for item in questions],
    )
    answers = {item.index: item for item in review.answers}
    if len(review.answers) != len(questions) or answers.keys() != {item["index"] for item in questions}:
        raise ValueError("Paper reviewer did not give an answer to each sampled question.")
    return {
        "model": model,
        "rows": [
            {
                **item, **answers[item["index"]].model_dump(),
                "correct": item["expected"] == answers[item["index"]].option.strip().upper(),
            }
            for item in questions
        ],
    }


async def mcp_selection() -> dict:
    expected = {
        "search_materials", "list_subjects", "list_chapters", "get_exam_format",
        "generate_practice_quiz", "generate_exam", "mark_exam",
    }
    discovery_error = None
    discovered = set()
    catalogue = []
    format_ok = False
    try:
        async with asyncio.timeout(25):
            async with Client(local_server_parameters(), read_timeout_seconds=15) as client:
                tools = await client.list_tools()
                discovered = {tool.name for tool in tools.tools}
                catalogue = [{"name": tool.name, "description": tool.description} for tool in tools.tools]
                response = await client.call_tool("get_exam_format", {"subject": "physics", "paper": 1})
                format_ok = not response.is_error and response.structured_content["max_marks"] == 40
    except Exception as error:
        discovery_error = type(error).__name__
    transport = SimpleNamespace(call_tool=AsyncMock(return_value=SimpleNamespace(
        is_error=False, structured_content={"passages": []},
    )))
    rows = []
    for question, collection in (
        ("What is displacement?", None), ("How does a catalyst help?", "sec-2027-chemistry"),
        ("Explain osmosis.", "sec-2027-biology"),
    ):
        search = MCPRetriever(MCPConnection(transport, asyncio.get_running_loop()), SearchScope(collection=collection))
        await asyncio.to_thread(search.search, question, 5)
        tool, arguments = transport.call_tool.await_args.args
        rows.append({
            "question": question, "expected": "search_materials", "actual": tool,
            "correct": tool == "search_materials" and arguments["query"] == question
            and arguments["collection"] == collection and arguments["top_k"] == 5,
        })
    return {
        "rows": rows, "expected_tools": sorted(expected), "discovered_tools": sorted(discovered),
        "discovery_ok": discovered == expected, "format_tool_ok": format_ok, "discovery_error": discovery_error,
        "catalogue": catalogue,
    }


def external_tool_choices(judge: Judge, catalogue: list[dict]) -> dict:
    """Probe live model selection over the advertised catalogue without executing choices."""
    tasks = [
        ("Find a study passage about the distance-time graph in Physics.", "search_materials"),
        ("Which syllabus subjects are available in this collection?", "list_subjects"),
        ("Show the chapters indexed for the Biology collection.", "list_chapters"),
        ("Tell me the duration and marks for Chemistry Paper 2 without creating a paper.", "get_exam_format"),
        ("Give me one practice question about osmosis.", "generate_practice_quiz"),
        ("Create a complete Additional Mathematics Paper 1.", "generate_exam"),
        ("Grade the answers I’m submitting for my previously saved exam.", "mark_exam"),
    ]
    if not catalogue:
        return {"rows": [], "error": "Catalogue unavailable"}
    chosen, _, model = judge.structured(
        ToolChoices,
        "For each independent request choose exactly one listed tool by name, or 'none' if no tool fits. "
        "Classify intent independently of missing arguments. Return the numbered choices without calling any tool.",
        catalogue=catalogue, requests=numbered([text for text, _ in tasks]),
    )
    mapping = {choice.index: choice.tool for choice in chosen.selections}
    if len(chosen.selections) != len(tasks) or mapping.keys() != set(range(1, len(tasks) + 1)):
        raise ValueError("Tool choice judge did not return one indexed choice per request.")
    return {
        "model": model,
        "rows": [
            {"request": text, "expected": expected, "actual": mapping[index], "correct": expected == mapping[index]}
            for index, (text, expected) in enumerate(tasks, 1)
        ],
    }
