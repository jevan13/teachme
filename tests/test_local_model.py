"""Regression tests for the vLLM tutor adapter."""

import json
from contextlib import nullcontext
from types import SimpleNamespace
from unittest import TestCase
from unittest.mock import Mock, patch

from fastapi.testclient import TestClient
from openai import APIConnectionError

from teachme.answer import generate_answer_result
from teachme.api import app
from teachme.local_model import DEFAULT_VLLM_MODEL, local_client, local_tutor_model
from teachme.prompting import build_prompt
from teachme.question_workflow import run_question
from teachme.study_workflow import classify_with_model


QUESTION = "Why does molten sodium chloride conduct electricity?"
QUOTE = "Mobile ions carry charge."
SOURCE = "TeachMe starter notes (K324 03)"


def completion(content: str) -> SimpleNamespace:
    return SimpleNamespace(
        choices=[SimpleNamespace(message=SimpleNamespace(content=content))], usage=None,
    )


class LocalTutorTests(TestCase):
    def test_local_power_rule_calculates_only_with_grounded_evidence(self) -> None:
        rule = "The power rule gives the derivative of ax^n as anx^(n-1)."
        hit = {"source": "TeachMe starter notes (K341 C1)", "page": None, "text": rule, "score": 1.0}
        client = Mock()
        for question, expected in (
            ("What is the derivative of 3x^2?", "6x."),
            ("What is the derivative of x^4?", "4x^3."),
            ("What is the derivative of T^(-3)?", "-3T^-4."),
        ):
            with self.subTest(question=question):
                answer = generate_answer_result(build_prompt(question, [hit]), client, local=True)
                self.assertTrue(answer.answer.endswith(expected))
                self.assertEqual(answer.citations, ["[TeachMe starter notes (K341 C1)]"])
        client.chat.completions.create.assert_not_called()
        client.chat.completions.create.return_value = completion('{"supported":false,"answer":"","evidence":[]}')
        unsupported = build_prompt("What is the derivative of x^4?", [{**hit, "text": "Integration finds area."}])
        self.assertFalse(generate_answer_result(unsupported, client, local=True).supported)
        client.chat.completions.create.assert_called_once()

    def test_hint_request_does_not_calculate_or_prompt_for_the_final_answer(self) -> None:
        rule = "The power rule gives the derivative of ax^n as anx^(n-1)."
        retriever = Mock()
        retriever.search.return_value = [
            {"source": "TeachMe starter notes (K341 C1)", "page": None, "text": rule, "score": 1.0},
        ]
        client = Mock()
        client.chat.completions.create.return_value = completion(json.dumps({
            "supported": True,
            "answer": "Use the exponent as a multiplier.",
            "evidence": [{"passage_id": 1, "quote": rule}],
        }))
        with (
            patch("teachme.question_workflow.local_tutor_model", return_value=DEFAULT_VLLM_MODEL),
            patch("teachme.question_workflow.local_client", return_value=nullcontext(client)),
        ):
            result = run_question(
                retriever, "What is the derivative of x^4?", 3, history=[], rewrite=False, hint_only=True,
            )
        self.assertEqual(result.answer, "Use the exponent as a multiplier.")
        instructions = client.chat.completions.create.call_args.kwargs["messages"][0]["content"]
        self.assertIn("Leave the final answer", instructions)
        self.assertNotIn("state the final result", instructions)
        self.assertNotIn("Answer the current question directly", instructions)

    def test_separate_local_credentials(self) -> None:
        with patch("teachme.local_model.setting", return_value=None):
            self.assertIsNone(local_tutor_model())
        with (
            patch("teachme.local_model.setting", side_effect={"TEACHME_LLM_PROVIDER": "vllm"}.get),
            patch("teachme.local_model.OpenAI") as constructor,
        ):
            self.assertEqual(local_tutor_model(), DEFAULT_VLLM_MODEL)
            local_client()
            constructor.assert_called_once_with(
                base_url="http://127.0.0.1:8002/v1", api_key="EMPTY", timeout=60, max_retries=0,
            )

    def test_local_rewriting_answer_and_citation(self) -> None:
        retriever = Mock()
        retriever.search.return_value = [{"source": SOURCE, "page": None, "text": QUOTE, "score": 1.0}]
        client = Mock()
        client.chat.completions.create.side_effect = [
            completion("molten sodium chloride mobile ions electrical conduction"),
            completion(json.dumps({
                "supported": True, "answer": QUOTE, "evidence": [{"passage_id": 1, "quote": QUOTE}],
            })),
        ]
        with (
            patch("teachme.question_workflow.local_tutor_model", return_value=DEFAULT_VLLM_MODEL),
            patch("teachme.question_workflow.local_client", return_value=nullcontext(client)),
            patch("teachme.question_workflow.create_client", side_effect=AssertionError("Unexpected OpenAI call")),
        ):
            result = run_question(retriever, QUESTION, 3, history=[], rewrite=True)
        self.assertTrue(result.supported)
        self.assertEqual(result.citations, [f"[{SOURCE}]"])
        request = client.chat.completions.create.call_args.kwargs
        self.assertEqual(request["response_format"]["json_schema"]["name"], "GroundedAnswer")
        self.assertEqual(json.loads(request["messages"][1]["content"])["question"], QUESTION)

    def test_local_classifier_uses_vllm(self) -> None:
        client = Mock()
        client.chat.completions.create.return_value = completion('{"intent":"ask","topic":null}')
        with (
            patch("teachme.study_workflow.local_tutor_model", return_value=DEFAULT_VLLM_MODEL),
            patch("teachme.study_workflow.local_client", return_value=nullcontext(client)),
            patch("teachme.study_workflow.model_step", side_effect=AssertionError("Unexpected OpenAI call")),
        ):
            self.assertEqual(classify_with_model({"message": QUESTION}).intent, "ask")

    def test_unavailable_local_server_returns_503(self) -> None:
        retriever = Mock()
        retriever.search.return_value = [{"source": SOURCE, "page": None, "text": QUOTE, "score": 1.0}]
        client = Mock()
        client.chat.completions.create.side_effect = APIConnectionError(request=Mock(headers={}))
        with (
            patch("teachme.study_workflow.retriever_for", return_value=retriever),
            patch("teachme.question_workflow.local_tutor_model", return_value=DEFAULT_VLLM_MODEL),
            patch("teachme.question_workflow.local_client", return_value=nullcontext(client)),
            patch("teachme.question_workflow.create_client", side_effect=AssertionError("Unexpected OpenAI call")),
            TestClient(app) as web,
        ):
            response = web.post("/ask", json={"question": QUESTION})
        self.assertEqual(response.status_code, 503)
        self.assertIn("local vLLM server", response.json()["detail"])
