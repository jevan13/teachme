"""Run TeachMe's repeatable PostgreSQL and chat evaluations."""

import argparse
import hashlib
import random
import sqlite3
import sys
from collections import defaultdict
from collections.abc import Callable
from contextlib import ExitStack, closing
from pathlib import Path
from time import perf_counter

from openai import OpenAIError

from evals.journal import Journal, report
from evals.scoring import EvaluationCase, Judge, JudgeOutputError
from evals.validate import DATASET, ROOT
from teachme.answer import DEFAULT_MODEL, AnswerResult, create_client
from teachme.benchmark import (
    PROFILES,
    BenchmarkQuestion,
    RelevantPassage,
    first_relevant_rank,
    validate_labels,
)
from teachme.embeddings import MODEL_NAME
from teachme.local_model import local_tutor_model
from teachme.postgres_store import PostgresRetriever, database
from teachme.prompting import retrieve_passages
from teachme.question_trace import TraceEvent, trace_question
from teachme.reranking import RERANK_MODEL
from teachme.study_models import AutoStudyRequest
from teachme.study_workflow import StudyState, study_graph
from teachme.vector_search import SearchHit


def label(case: EvaluationCase) -> RelevantPassage:
    return RelevantPassage(
        source=case.supporting_evidence.source, page=None, contains=case.supporting_evidence.excerpt,
    )


def load_dataset(path: Path) -> list[EvaluationCase]:
    cases = [
        EvaluationCase.model_validate_json(line)
        for line in path.read_text(encoding="utf-8-sig").splitlines()
        if line.strip()
    ]
    if not cases or len({case.id for case in cases}) != len(cases):
        raise ValueError("The evaluation dataset requires unique IDs and at least one case.")
    for case in cases:
        strings = (case.id, case.question, case.subject, case.chapter, case.difficulty, case.expected_answer)
        if any(not text.strip() for text in strings) or not case.required_details or any(
            not detail.strip() for detail in case.required_details
        ):
            raise ValueError(f"{case.id}: missing question, reference details, or required metadata.")
        label(case)
    return cases


def select_cases(cases: list[EvaluationCase], args: argparse.Namespace) -> list[EvaluationCase]:
    if args.ids:
        by_id = {case.id: case for case in cases}
        if missing := sorted(set(args.ids) - by_id.keys()):
            raise ValueError(f"Unknown question IDs: {', '.join(missing)}")
        return [by_id[key] for key in dict.fromkeys(args.ids)]
    if args.all:
        return cases
    rng = random.Random(args.seed)
    subjects: dict[str, list[EvaluationCase]] = defaultdict(list)
    for case in cases:
        subjects[case.subject].append(case)
    pools = [subjects[key] for key in sorted(subjects)]
    for pool in pools:
        rng.shuffle(pool)
    rng.shuffle(pools)
    order = [
        pool[index] for index in range(max(map(len, pools))) for pool in pools if index < len(pool)
    ]
    return order[:args.limit]


def context_for_scoring(events: list[TraceEvent]) -> list[SearchHit]:
    for event in reversed(events):
        if event["stage"] in ("prompt", "direct_answer"):
            return event["passages"]
    return events[-1]["passages"] if events else []


def scope(case: EvaluationCase, scoped: bool) -> tuple[str | None, str | None]:
    return (case.collection, case.chapter) if scoped else (None, None)


def ranks(case: EvaluationCase, trace: list[TraceEvent], top_k: int) -> dict:
    first = next((event for event in trace if event["stage"] == "retrieval"), None)
    gold = [label(case)]
    rank = first_relevant_rank(first["passages"], gold, top_k) if first else None
    contexts = context_for_scoring(trace)
    return {
        "first_relevant_rank": rank,
        "hit_at_3": rank is not None and rank <= 3 if first and top_k >= 3 else None,
        "hit_at_5": rank is not None and rank <= 5 if first and top_k >= 5 else None,
        "labelled_evidence_in_context": first_relevant_rank(
            contexts, gold, len(contexts),
        ) is not None,
    }


class Capture:
    def __init__(self, args: argparse.Namespace) -> None:
        self.args = args
        self.search_mode = args.profile.removesuffix("-rerank")
        self.rerank = args.profile == "hybrid-rerank"
        self.retrievers: dict[tuple[str | None, str | None], PostgresRetriever] = {}

    def __call__(self, case: EvaluationCase) -> dict:
        collection, chapter = key = scope(case, self.args.scoped)
        started = perf_counter()
        with trace_question() as trace:
            if self.args.mode == "live":
                request = AutoStudyRequest(
                    action="auto", question=case.question, collection=collection, chapter=chapter,
                    mode=self.search_mode, rerank=self.rerank, rewrite=self.args.rewrite,
                    top_k=self.args.top_k, open_exam_workspace=True,
                )
                # Stop before a misrouted quiz or exam can incur calls or create records.
                state = study_graph.invoke(
                    StudyState(request=request), interrupt_before=["examiner", "generate_exam"],
                )
                result = state.get("result")
                if isinstance(result, AnswerResult):
                    payload = {"status": "answered" if result.supported else "declined", **result.model_dump()}
                else:
                    payload = {"status": "routing_error", "route_result": type(result).__name__ if result else None}
            else:
                if key not in self.retrievers:
                    self.retrievers[key] = PostgresRetriever(
                        collection, chapter, mode=self.search_mode, rerank=self.rerank,
                    )
                retrieve_passages(self.retrievers[key], case.question, top_k=self.args.top_k)
                payload = {"status": "retrieved"}
        return {
            **payload, **ranks(case, trace, self.args.top_k),
            "trace": trace, "capture_seconds": round(perf_counter() - started, 4),
        }


def corpus_snapshot(cases: list[EvaluationCase]) -> list[list[str]]:
    validate_labels([
        BenchmarkQuestion(id=case.id, collection=case.collection, question=case.question, relevant=[label(case)])
        for case in cases
    ])
    with database() as conn:
        rows = conn.execute("SELECT name, model, fingerprint FROM teachme_collections ORDER BY name").fetchall()
    return [list(row) for row in rows]


def implementation_hash() -> str:
    digest = hashlib.sha256()
    for directory in ("teachme", "evals"):
        for path in sorted((ROOT / directory).rglob("*.py")):
            digest.update(path.relative_to(ROOT).as_posix().encode())
            digest.update(b"\0")
            digest.update(path.read_bytes())
    return digest.hexdigest()


def create_manifest(args: argparse.Namespace, cases: list[EvaluationCase], corpus: list[list[str]]) -> dict:
    local_model = local_tutor_model() if args.mode == "live" else None
    return {
        "mode": args.mode, "profile": args.profile, "top_k": args.top_k, "scoped": args.scoped,
        "model_rewrite": args.mode == "live" and args.rewrite,
        "app_model": (local_model or DEFAULT_MODEL) if args.mode == "live" else None,
        "app_provider": ("vllm" if local_model else "openai") if args.mode == "live" else None,
        "judge_model": args.judge_model if args.mode != "rank-only" else None,
        "relevancy_encoder": MODEL_NAME if args.mode == "live" else None,
        "reranker": RERANK_MODEL if args.profile == "hybrid-rerank" else None,
        "dataset_sha256": hashlib.sha256(args.dataset.read_bytes()).hexdigest(),
        "implementation_sha256": implementation_hash(),
        "seed": args.seed, "cases": [case.id for case in cases],
        "corpus": corpus, "python": sys.version.split()[0],
    }


def execute(
    cases: list[EvaluationCase], args: argparse.Namespace, manifest: dict,
    capture: Callable[[EvaluationCase], dict], judge: Judge | None,
) -> dict:
    directory = args.output
    directory.mkdir(parents=True, exist_ok=True)
    with closing(sqlite3.connect(directory / "run.sqlite3", timeout=5)) as conn:
        journal = Journal(conn, manifest)
        try:
            for index, case in enumerate(cases, 1):
                data = journal.stage(case.id, "capture", lambda: capture(case))
                if judge is not None and data["status"] != "routing_error":
                    passages = context_for_scoring(data["trace"])
                    journal.stage(case.id, "context", lambda: judge.context(case, passages))
                    if data["status"] == "answered":
                        answer = data["answer"]
                        journal.stage(case.id, "faithfulness", lambda: judge.faithfulness(case.question, answer, passages))
                        journal.stage(case.id, "relevancy", lambda: judge.relevancy(case.question, answer))
                if index % 10 == 0 or index == len(cases):
                    print(f"{index}/{len(cases)} cases complete", flush=True)
        finally:
            with conn:
                conn.execute("BEGIN IMMEDIATE")
                summary = report(directory, manifest, journal.results(
                    [case.model_dump() for case in cases], args.mode,
                ))
    return summary


def run(args: argparse.Namespace) -> dict:
    cases = select_cases(load_dataset(args.dataset), args)
    manifest = create_manifest(args, cases, corpus_snapshot(cases))
    capture = Capture(args)
    with ExitStack() as stack:
        judge = None
        if args.mode != "rank-only":
            client = stack.enter_context(create_client())
            judge = Judge(client.with_options(max_retries=0, timeout=60), args.judge_model)
        return execute(cases, args, manifest, capture, judge)


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--dataset", type=Path, default=DATASET)
    parser.add_argument("--output", type=Path, required=True, help="Run directory. Reuse it to resume.")
    parser.add_argument("--mode", choices=("rank-only", "retrieval", "live"), default="live")
    parser.add_argument("--profile", choices=PROFILES, default="hybrid")
    parser.add_argument("--top-k", type=int, choices=range(1, 21), default=5, metavar="1..20")
    parser.add_argument("--scoped", action="store_true", help="Supply the labelled subject and chapter.")
    parser.add_argument("--rewrite", action=argparse.BooleanOptionalAction, default=True)
    parser.add_argument("--judge-model", default=DEFAULT_MODEL)
    parser.add_argument("--seed", type=int, default=42)
    sample = parser.add_mutually_exclusive_group(required=True)
    sample.add_argument("--limit", type=int, help="Size of a deterministic round-robin subject sample.")
    sample.add_argument("--all", action="store_true", help="Run the entire dataset.")
    sample.add_argument("--id", dest="ids", action="append", help="Select a question ID. Repeat for more.")
    return parser


def main() -> None:
    parser = build_parser()
    args = parser.parse_args()
    if args.limit is not None and args.limit < 1:
        parser.error("--limit must be positive.")
    try:
        summary = run(args)
    except KeyboardInterrupt:
        parser.exit(130, "Evaluation interrupted. Repeat the command to resume.\n")
    except OpenAIError as error:
        parser.exit(1, f"Evaluation paused ({type(error).__name__}). Repeat the command to resume.\n")
    except (JudgeOutputError, ValueError, RuntimeError, sqlite3.Error, OSError) as error:
        parser.exit(1, f"Evaluation paused: {error}\n")
    for name, result in summary["overall"]["metrics"].items():
        mean = result["mean"]
        if mean is not None:
            print(f"{name}: {mean:.3f} (n={result['n']})")
    print(f"Reports: {args.output.resolve()}")


if __name__ == "__main__":
    main()
