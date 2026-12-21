"""Exercise evaluation metrics, graph context capture and resumable runs."""

import json
from argparse import Namespace
from pathlib import Path
from tempfile import TemporaryDirectory
from types import SimpleNamespace
from unittest import TestCase
from unittest.mock import MagicMock, Mock, patch

import numpy as np

from evals.retrieval_experiment import evidence_coverage
from evals.run import Capture, context_for_scoring, execute
from evals.scoring import (
    ContextJudgment,
    EvaluationCase,
    Judge,
    JudgeOutputError,
    RelevancyJudgment,
    Verdict,
    average_precision,
    ordered_flags,
)
from teachme.answer import AnswerResult, SupportingExcerpt, abstained_answer, verify_citations
from teachme.observability import observation, openai_usage, study_trace
from teachme.prompting import format_passages
from teachme.question_trace import record_context, trace_question
from teachme.study_models import TutorRequest

CASE = EvaluationCase(
    id="example-1", subject="physics", chapter="02", difficulty="easy",
    question="I walked 20 m east in 4 s. What was my average velocity?",
    expected_answer="5 m/s east", required_details=["5 m/s", "east"],
    supporting_evidence={"source": "Physics", "excerpt": "velocity is displacement divided by time"},
)
HIT = {
    "text": "Average velocity is displacement divided by time.",
    "source": "Physics", "page": None, "score": 0.9,
}
ANSWER = AnswerResult(supported=True, answer="5 m/s east", citations=["[Physics]"])


class ObservabilityTests(TestCase):
    def test_study_trace_exports_error_type_and_keeps_error_payload_local(self) -> None:
        client = MagicMock()
        manager = client.start_as_current_observation.return_value
        with patch("teachme.observability.trace_client", return_value=client):
            with self.assertRaisesRegex(RuntimeError, "private diagnostic"):
                with study_trace():
                    raise RuntimeError("private diagnostic")
        manager.__enter__.return_value.update.assert_called_once_with(
            level="ERROR", status_message="RuntimeError",
        )
        manager.__exit__.assert_called_once()
        self.assertEqual(manager.__exit__.call_args.args[-3:], (None, None, None))

    def test_generation_reports_cached_tokens_without_double_counting(self) -> None:
        client = MagicMock()
        root, generation = MagicMock(), MagicMock()
        client.start_as_current_observation.side_effect = [root, generation]
        response = SimpleNamespace(model="test-model", usage=SimpleNamespace(
            input_tokens=100, output_tokens=30,
            input_tokens_details=SimpleNamespace(cached_tokens=60),
        ))
        with patch("teachme.observability.trace_client", return_value=client):
            with study_trace(), observation("openai-answer", "generation"):
                openai_usage(response)
        generation.__enter__.return_value.update.assert_called_once_with(
            model="test-model", usage_details={"input": 40, "input_cached_tokens": 60, "output": 30},
        )


class MetricTests(TestCase):
    def test_coverage_unions_evidence_from_overlapping_chunks(self) -> None:
        first = {**HIT, "text": "velocity is displacement"}
        second = {**HIT, "text": "displacement divided by time"}
        self.assertLess(evidence_coverage(CASE, [first]), 1)
        self.assertEqual(evidence_coverage(CASE, [first, second]), 1)
        self.assertEqual(evidence_coverage(CASE, [{**HIT, "source": "Different notes"}]), 0)

    def test_trace_records_only_valid_citation_quotes(self) -> None:
        passages = format_passages([HIT])
        with trace_question() as events:
            record_context("prompt", None, [HIT])
            self.assertEqual(verify_citations(passages, [
                SupportingExcerpt(passage_id=1, quote="displacement divided by time"),
            ]), ["[Physics]"])
            self.assertEqual(events[0]["citations"][0]["quote"], "displacement divided by time")
            record_context("prompt", None, [HIT])
            self.assertEqual(verify_citations(passages, [
                SupportingExcerpt(passage_id=1, quote="invented quote"),
            ]), [])
            self.assertNotIn("citations", events[1])

    def test_ranked_precision_and_judgment_alignment(self) -> None:
        self.assertAlmostEqual(average_precision([False, True, True]), (1 / 2 + 2 / 3) / 2)
        self.assertEqual(average_precision([False, False]), 0)
        self.assertEqual(average_precision([True, False]), 1)
        with self.assertRaises(JudgeOutputError):
            ordered_flags([Verdict(index=1, supported=True, reason="Repeated") for _ in range(2)], 2)

    def test_partial_context_recall(self) -> None:
        judge = Judge(Mock(), "judge")
        response = ContextJudgment(
            passage_verdicts=[Verdict(index=1, supported=True, reason="Provides the formula")],
            detail_verdicts=[
                Verdict(index=2, supported=False, reason="Direction is missing"),
                Verdict(index=1, supported=True, reason="Provides the formula"),
            ],
        )
        with patch.object(judge, "structured", return_value=(response, None, "judge")):
            result = judge.context(CASE, [HIT])
        self.assertEqual(result["context_recall"], 0.5)
        self.assertEqual(result["context_precision"], 1)

    def test_relevancy_uses_blind_reverse_questions_and_cosine(self) -> None:
        judge = Judge(Mock(), "judge")
        response = RelevancyJudgment(noncommittal=False, reverse_questions=["Q1?", "Q2?", "Q3?"])
        with (
            patch.object(judge, "structured", return_value=(response, None, "judge")) as call,
            patch("evals.scoring.retrieval_model") as encoder,
        ):
            encoder.return_value.encode.return_value = np.array([[1, 0], [1, 0], [0, 1], [0.6, 0.8]])
            result = judge.relevancy(CASE.question, ANSWER.answer)
        self.assertEqual(call.call_args.kwargs, {"answer": ANSWER.answer})
        self.assertAlmostEqual(result["answer_relevancy"], (1 + 0 + 0.6) / 3)


class PipelineTests(TestCase):
    def test_captures_actual_prompt_from_successful_retry(self) -> None:
        args = Namespace(mode="live", profile="hybrid", scoped=False, rewrite=False, top_k=5)
        retriever = Mock()
        wrong_hit = {**HIT, "text": "Average speed uses distance."}
        retriever.search.side_effect = [[wrong_hit], [HIT], [HIT]]
        with (
            patch("evals.run.AutoStudyRequest", side_effect=lambda **kw: TutorRequest(
                **{**kw, "action": "ask"},
            )),
            patch("teachme.study_workflow.retriever_for", return_value=retriever),
            patch("teachme.study_workflow.velocity_formula_hits", return_value=[]),
            patch("teachme.question_workflow.QuestionContext.client"),
            patch("teachme.question_workflow.rewrite_query", return_value=CASE.question),
            patch(
                "teachme.question_workflow.generate_answer_result",
                side_effect=[abstained_answer(), ANSWER],
            ),
        ):
            result = Capture(args)(CASE)
        self.assertEqual(result["status"], "answered")
        self.assertEqual(
            [event["stage"] for event in result["trace"]], ["retrieval", "prompt", "retrieval", "prompt"],
        )
        self.assertFalse(result["hit_at_5"])
        self.assertIn(HIT, context_for_scoring(result["trace"]))
        self.assertTrue(result["labelled_evidence_in_context"])

    def test_misrouted_quiz_is_classified_without_generating_it(self) -> None:
        args = Namespace(mode="live", profile="hybrid", scoped=False, rewrite=False, top_k=5)
        case = CASE.model_copy(update={"question": "Quiz me on catalysts"})
        result = Capture(args)(case)
        self.assertEqual(result["status"], "routing_error")
        self.assertEqual(result["trace"], [])

    def test_resume_reuses_capture_and_context_and_retries_failed_stage(self) -> None:
        capture = Mock(return_value={"status": "answered", "answer": ANSWER.answer, "trace": []})
        judge = Mock()
        judge.context.return_value = {"context_precision": 0, "context_recall": 0}
        judge.faithfulness.side_effect = [JudgeOutputError("try again"), {"faithfulness": 0.5}]
        judge.relevancy.return_value = {"answer_relevancy": 0.8}
        with TemporaryDirectory() as directory:
            output = Path(directory)
            args = Namespace(mode="live", output=output)
            with self.assertRaises(JudgeOutputError):
                execute([CASE], args, {"test": 1}, capture, judge)
            partial = json.loads((output / "results.jsonl").read_text(encoding="utf-8"))
            self.assertFalse(partial["complete"])
            self.assertEqual(partial["errors"], {"faithfulness": "JudgeOutputError"})
            final = execute([CASE], args, {"test": 1}, capture, judge)["overall"]
            with self.assertRaises(ValueError):
                execute([CASE], args, {"test": 2}, capture, judge)
        capture.assert_called_once()
        judge.context.assert_called_once()
        self.assertEqual(final["metrics"]["faithfulness"], {"mean": 0.5, "n": 1})
        self.assertEqual(final["completed"], 1)
        self.assertEqual(final["cases_with_errors"], 0)
