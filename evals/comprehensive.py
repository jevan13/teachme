"""Run the extended TeachMe evaluation and assemble a Markdown report."""

import argparse
import asyncio
import hashlib
import io
import json
import sqlite3
import unittest
from argparse import Namespace
from collections.abc import Callable, Iterator
from contextlib import closing
from pathlib import Path

from openai import OpenAIError

from evals.agent_experiment import (
    answer_quality,
    check_abstention,
    external_tool_choices,
    generate_paper_task,
    generate_quiz,
    grade_batch,
    mcp_selection,
    review_paper,
    review_quiz,
    routing,
    tutor_capture,
)
from evals.journal import Journal
from evals.retrieval_experiment import BASE_OVERLAP, BASE_SIZE, CORPUS, LocalIndex, run_retrieval
from evals.run import implementation_hash, load_dataset, select_cases
from evals.scoring import Judge
from evals.validate import DATASET, ROOT
from teachme.answer import DEFAULT_MODEL, create_client
from teachme.embeddings import MODEL_NAME

AGENT_CASES = ROOT / "evals/agent-cases.json"
RECOVERY = {
    "test_captures_actual_prompt_from_successful_retry": ("Tutor widened retry", "recovery"),
    "test_retry_can_add_a_scoped_starter_passage_when_ranked_hits_do_not_change": ("Scoped evidence recovery", "recovery"),
    "test_examiner_passes_sources_and_retry_feedback_to_the_model": ("Quiz draft retry feedback", "recovery"),
    "test_rejected_exam_batch_is_split_without_accepting_unverified_questions": ("Exam batch splitting", "recovery"),
    "test_written_marker_retries_an_invalid_submission_quote": ("Written marking retry", "recovery"),
    "test_tutor_falls_back_to_direct_retrieval_on_transport_failure": ("MCP transport fallback", "recovery"),
    "test_resumed_turn_reuses_completed_node_and_completed_result": ("Resume completed graph nodes", "recovery"),
    "test_checkpoint_recovers_a_saved_quiz_after_interruption_without_duplication": ("PostgreSQL quiz recovery", "recovery"),
    "test_nested_tutor_resume_reuses_rewrite_and_retrieval_with_saved_history": ("PostgreSQL nested tutor recovery", "recovery"),
    "test_two_quiz_rejections_stop_the_loop_without_saving": ("Quiz retry limit", "safe_stop"),
    "test_verifier_rejection_stops_marking_without_saving_a_grade": ("Reject unverified grade", "safe_stop"),
}


def digest(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def dump(path: Path, value: dict) -> None:
    temporary = path.with_suffix(".tmp")
    temporary.write_text(json.dumps(value, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    temporary.replace(path)


def selected_tests(suite: unittest.TestSuite) -> Iterator[unittest.TestCase]:
    for item in suite:
        if isinstance(item, unittest.TestSuite):
            yield from selected_tests(item)
        elif item.id().rsplit(".", 1)[-1] in RECOVERY:
            yield item


def verify_recovery() -> dict:
    tests = list(selected_tests(unittest.defaultTestLoader.discover(str(ROOT / "tests"))))
    found = set()
    results = []
    for test in tests:
        method = test.id().rsplit(".", 1)[-1]
        found.add(method)
        name, kind = RECOVERY[method]
        outcome = unittest.TextTestRunner(stream=io.StringIO()).run(unittest.TestSuite([test]))
        status = "skipped" if outcome.skipped else "passed" if outcome.wasSuccessful() else "failed"
        results.append({"name": name, "type": kind, "status": status, "test": test.id()})
    for method in RECOVERY.keys() - found:
        name, kind = RECOVERY[method]
        results.append({"name": name, "type": kind, "status": "missing", "test": method})
    return {"recovery": results, "mcp": asyncio.run(mcp_selection())}


def live(args: argparse.Namespace) -> dict:
    data = json.loads(AGENT_CASES.read_text(encoding="utf-8"))
    cases = select_cases(load_dataset(DATASET), Namespace(
        ids=None, all=False, seed=42, limit=args.answer_limit,
    ))
    manifest = {
        "experiment": "live-agents-local-semantic",
        "dataset": digest(DATASET), "cases": digest(AGENT_CASES),
        "corpus": digest(CORPUS / "starter-notes.json"), "implementation": implementation_hash(),
        "judge": args.judge_model, "app_model": DEFAULT_MODEL,
        "answer_ids": [case.id for case in cases], "mark_repeats": args.mark_repeats,
    }
    index = LocalIndex.build(BASE_SIZE, BASE_OVERLAP, MODEL_NAME)
    result = {"manifest": manifest, "answers": [], "unanswerable": [], "routes": [], "quizzes": [], "marking": []}
    with (
        closing(sqlite3.connect(args.output / "agents.sqlite3")) as db,
        create_client() as client,
    ):
        journal = Journal(db, manifest)
        judge = Judge(client.with_options(max_retries=0, timeout=60), args.judge_model)

        def stage(case_id: str, name: str, operation: Callable[[], dict]) -> dict:
            try:
                return journal.stage(case_id, name, operation)
            except (RuntimeError, ValueError, OpenAIError) as error:
                print(f"{case_id}/{name}: {type(error).__name__}", flush=True)
                return {"error": type(error).__name__}

        for case in cases:
            print(f"Tutor: {case.id}", flush=True)
            outcome = stage(case.id, "capture", lambda: tutor_capture(index, case.question))
            scores = stage(case.id, "quality", lambda: answer_quality(judge, case.question, outcome)) if "error" not in outcome else {}
            result["answers"].append({
                "id": case.id, "subject": case.subject, "question": case.question,
                "expected_answer": case.expected_answer, "outcome": outcome, **scores,
            })
            dump(args.output / "agents.json", result)
        for case in data["unanswerable"]:
            print(f"Unanswerable: {case['id']}", flush=True)
            outcome = stage(case["id"], "capture", lambda: tutor_capture(index, case["question"]))
            scores = stage(case["id"], "abstention", lambda: check_abstention(judge, case, outcome)) if "error" not in outcome else {}
            result["unanswerable"].append({**case, "outcome": outcome, **scores})
            dump(args.output / "agents.json", result)
        for case in data["routes"]:
            print(f"Routing: {case['id']}", flush=True)
            result["routes"].append({**case, **stage(case["id"], "route", lambda: routing(case))})
            dump(args.output / "agents.json", result)
        for case in data["quizzes"]:
            print(f"Quiz: {case['id']}", flush=True)
            outcome = stage(case["id"], "generate", lambda: generate_quiz(index, case))
            scores = stage(case["id"], "review", lambda: review_quiz(judge, case, outcome)) if "error" not in outcome else {}
            result["quizzes"].append({**case, "outcome": outcome, **scores})
            dump(args.output / "agents.json", result)
        for run in range(args.mark_repeats):
            print(f"Written marking: repeat {run + 1}", flush=True)
            for start in range(0, len(data["marking"]), 4):
                batch = data["marking"][start:start + 4]
                marks = stage(f"marking-{run}-{start}", "grades", lambda: grade_batch(batch))
                result["marking"].extend({
                    **case, "repeat": run + 1, **marks.get(case["id"], {"error": marks.get("error", "missing")}),
                } for case in batch)
            dump(args.output / "agents.json", result)
        result["paper"] = stage("physics-paper-1", "generate", generate_paper_task)
    return result


def parser() -> argparse.ArgumentParser:
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument(
        "--section",
        choices=("retrieval", "live", "verification", "tool-choice", "paper-check", "report", "all"),
        default="all",
    )
    cli.add_argument("--output", type=Path, default=ROOT / "output/evals/comprehensive")
    cli.add_argument("--report", type=Path)
    cli.add_argument("--answer-limit", type=int, default=10)
    cli.add_argument("--rerank-limit", type=int, default=80)
    cli.add_argument("--mark-repeats", type=int, default=3)
    cli.add_argument("--judge-model", default=DEFAULT_MODEL)
    return cli


def main() -> None:
    cli = parser()
    args = cli.parse_args()
    if min(args.answer_limit, args.rerank_limit) < 1 or args.mark_repeats < 2:
        cli.error("Use positive sample sizes and at least two marking repeats.")
    args.output.mkdir(parents=True, exist_ok=True)
    from evals.comprehensive_report import write_report

    try:
        if args.section in ("all", "retrieval"):
            data = run_retrieval(load_dataset(DATASET), args.rerank_limit)
            dump(args.output / "retrieval.json", data)
        if args.section in ("all", "verification"):
            dump(args.output / "verification.json", verify_recovery())
        if args.section in ("all", "live"):
            dump(args.output / "agents.json", live(args))
        if args.section in ("all", "tool-choice"):
            verification_path = args.output / "verification.json"
            verification = json.loads(verification_path.read_text(encoding="utf-8")) if verification_path.exists() else {}
            mcp = verification.get("mcp", {})
            if not mcp.get("catalogue"):
                mcp = asyncio.run(mcp_selection())
            with create_client() as client:
                judge = Judge(client.with_options(max_retries=0, timeout=60), args.judge_model)
                dump(args.output / "tool-choice.json", external_tool_choices(judge, mcp.get("catalogue", [])))
        if args.section in ("all", "paper-check"):
            agents_path = args.output / "agents.json"
            agents = json.loads(agents_path.read_text(encoding="utf-8")) if agents_path.exists() else {}
            paper = agents.get("paper", {})
            if not paper.get("sampled_questions"):
                paper = generate_paper_task()
            with create_client() as client:
                judge = Judge(client.with_options(max_retries=0, timeout=60), args.judge_model)
                dump(args.output / "paper-check.json", review_paper(judge, paper))
    finally:
        destination = args.report or args.output / "evaluation-report.md"
        write_report(args.output, destination)
        print(f"Markdown report: {destination.resolve()}", flush=True)


if __name__ == "__main__":
    main()
