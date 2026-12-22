"""Regression tests for short study queries and one bounded retrieval retry."""

import json
from contextlib import nullcontext
from types import SimpleNamespace
from unittest import TestCase
from unittest.mock import Mock, patch

from teachme.answer import GroundedAnswer, abstained_answer
from teachme.prompting import build_retrieved_prompt
from teachme.query_rewriting import (
    ComparisonParts, ContextualQuery, local_search_query, resolve_follow_up, rewrite_query, search_scope_hint,
)
from teachme.question_workflow import run_question

QUESTIONS = (
    "how to differentiate x^3",
    "What is the derivative of x cubed?",
    "Using the power rule for differentiation, what is the derivative of x cubed?",
    "Differentiate x³.",
)
RULE = {
    "source": "differentiation.pdf", "page": 1,
    "text": "For y = x^(n), dy/dx = nx^(n-1).", "score": 1.0,
}
IRRELEVANT = {"source": "integration.pdf", "page": 2, "text": "Integration finds an area.", "score": 1.0}


class QueryRewritingTests(TestCase):
    def test_equivalent_power_questions_get_the_same_query(self) -> None:
        rewritten = [local_search_query(question) for question in QUESTIONS]
        self.assertEqual(rewritten, [QUESTIONS[2]] * len(QUESTIONS))
        self.assertIn("x squared", local_search_query("Differentiate x^2"))
        self.assertIn("t^-3", local_search_query("how to differentiate t⁻³"))
        self.assertIn("T^-3", local_search_query("Differentiate T^(-3)"))
        self.assertEqual(local_search_query("Differentiate x^(3"), "Differentiate x^(3")
        self.assertEqual(local_search_query("Differentiate x^3 sin x."), "Differentiate x^3 sin x.")
        self.assertEqual(local_search_query("What is the formula of sulfate, SO₄²⁻?"), "What is the formula of sulfate, SO₄²⁻?")

    def test_prompt_search_rewrites_without_changing_the_student_question(self) -> None:
        retriever = Mock()
        retriever.search.return_value = [RULE]
        prompt = build_retrieved_prompt(retriever, QUESTIONS[0], 3)
        retriever.search.assert_called_once_with(QUESTIONS[0], 3, search_query=QUESTIONS[2])
        self.assertEqual(json.loads(prompt["input"])["question"], QUESTIONS[0])

    def test_scope_hints_cover_all_subjects_and_uploads(self) -> None:
        for subject, chapter, name in (
            ("a-math", "C1", "Additional Mathematics"),
            ("e-math", "N3", "Mathematics"),
            ("physics", "02", "Physics"),
            ("chemistry", "10", "Chemistry"),
            ("biology", "02", "Biology"),
        ):
            with self.subTest(subject=subject):
                hint = search_scope_hint(f"sec-2027-{subject}", chapter)
                self.assertTrue(hint.startswith(name + " / "))
        self.assertIsNone(search_scope_hint("pdf-upload-example.pdf", None))

    def test_model_rewrite_keeps_scope_and_rejects_missing_quantities(self) -> None:
        client = Mock()
        client.responses.create.return_value.output_text = "reverse percentage original price"
        question = "How much was it before the 20% discount if it costs $48 now?"
        self.assertEqual(rewrite_query(question, client, "test-model", scope_hint="Mathematics / Percentage"), question)
        request = json.loads(client.responses.create.call_args.kwargs["input"])
        self.assertEqual(request["syllabus_scope"], "Mathematics / Percentage")
        client.responses.create.return_value.output_text = "reverse percentage original price from 48 after 20% discount"
        self.assertEqual(rewrite_query(question, client, "test-model"), client.responses.create.return_value.output_text)

    def test_follow_up_falls_back_when_the_resolved_question_drops_the_new_value(self) -> None:
        client = Mock()
        client.responses.parse.return_value.output_parsed = ContextualQuery(
            resolved_question="What is the derivative of x^3?", search_query="power rule x^3",
        )
        result = resolve_follow_up(
            "What about x^4?", client, "test-model",
            history=[{"question": QUESTIONS[0], "answer": "3x^2"}],
        )
        self.assertEqual(result.resolved_question, "What about x^4?")
        self.assertEqual(result.search_query, "What about x^4?")
        client.responses.parse.return_value.output_parsed = ContextualQuery(
            resolved_question="What is the derivative of x²?", search_query="power rule x²",
        )
        result = resolve_follow_up(
            "What about 3x^2?", client, "test-model",
            history=[{"question": QUESTIONS[0], "answer": "3x^2"}],
        )
        self.assertEqual(result.resolved_question, "What about 3x^2?")

    def test_comparison_follow_up_retains_the_students_explicit_condition(self) -> None:
        client = Mock()
        client.responses.parse.return_value.output_parsed = ComparisonParts(
            first_case="calcium carbonate powder", second_case="the same mass of chips", compared_quantity="gas produced",
        )
        previous = "Why does calcium carbonate powder react faster with acid than the same mass of chips?"
        question = "Would the powder produce more gas if both samples react completely with excess acid?"
        result = resolve_follow_up(
            question, client, "test-model", history=[{"question": previous, "answer": "More surface area."}],
        )
        self.assertIn("both samples react completely with excess acid", result.resolved_question)
        self.assertIn("final total gas produced", result.resolved_question)
        self.assertEqual(result.search_query, result.resolved_question)
        kwargs = client.responses.parse.call_args.kwargs
        self.assertEqual(json.loads(kwargs["input"]), {"previous_question": previous, "question": question})
        self.assertIn("exact quantity", kwargs["instructions"])

    def test_standalone_comparison_can_change_topics(self) -> None:
        previous = "Why does a powder react faster than chips?"
        question = "Is a concentrated sugar solution more likely to cause plasmolysis than a dilute solution?"
        client = Mock()
        client.responses.parse.return_value.output_parsed = ContextualQuery(
            resolved_question=question, search_query="osmosis plasmolysis concentrated sugar solution",
        )

        result = resolve_follow_up(
            question, client, "test-model", history=[{"question": previous, "answer": "More surface area."}],
        )

        self.assertEqual(result.resolved_question, question)
        self.assertIs(client.responses.parse.call_args.kwargs["text_format"], ContextualQuery)


class TutorRecoveryTests(TestCase):
    def setUp(self) -> None:
        self.client = Mock()
        self.enterContext(patch(
            "teachme.question_workflow.create_client", side_effect=lambda: nullcontext(self.client),
        ))

    def reply(self, *, supported: bool, text: str = "", quote: str = "") -> SimpleNamespace:
        return SimpleNamespace(output_parsed=GroundedAnswer(
            supported=supported, answer=text,
            evidence=[{"passage_id": 1, "quote": quote}] if quote else [],
        ))

    def test_power_question_uses_the_rule_without_a_model_rewrite(self) -> None:
        self.client.responses.parse.return_value = self.reply(supported=True, text="3x²", quote=RULE["text"])
        retriever = Mock()
        retriever.search.return_value = [RULE]
        result = run_question(
            retriever, QUESTIONS[0], 3, rewrite=False,
            history=[{"question": "What is integration?", "answer": "It can find areas."}],
        )
        self.assertEqual(result.answer, "3x²")
        self.assertEqual(result.citations, ["[differentiation.pdf, p. 1]"])
        retriever.search.assert_called_once_with(QUESTIONS[2], 3)
        self.client.responses.create.assert_not_called()

    def test_explicit_comparison_keeps_its_wording_after_other_turns(self) -> None:
        question = "Why does calcium carbonate powder react faster with acid than the same mass of chips?"
        quote = "The powder exposes more surface area than the same mass of chips."
        hit = {"source": "rates.pdf", "page": 1, "text": quote, "score": 1.0}
        self.client.responses.parse.return_value = self.reply(supported=True, text=quote, quote=quote)
        retriever = Mock()
        retriever.search.return_value = [hit]
        result = run_question(
            retriever, question, 3, rewrite=False,
            history=[{"question": "How long did the example take?", "answer": "Twenty seconds."}],
        )
        self.assertEqual(result.citations, ["[rates.pdf, p. 1]"])
        retriever.search.assert_called_once_with(question, 3)
        self.client.responses.parse.assert_called_once()
        payload = json.loads(self.client.responses.parse.call_args.kwargs["input"])
        self.assertEqual(payload["question"], question)
        self.assertNotIn("history", payload)

    def test_resolved_follow_up_is_sent_to_the_answer_model_after_retrieval(self) -> None:
        question = "What is the derivative of x^4?"
        query = "power rule differentiation x^4"
        self.client.responses.parse.side_effect = [
            SimpleNamespace(output_parsed=ContextualQuery(resolved_question=question, search_query=query)),
            self.reply(supported=False),
            self.reply(supported=True, text="4x³", quote=RULE["text"]),
        ]
        retriever = Mock()
        retriever.search.side_effect = [[IRRELEVANT], [RULE]]
        result = run_question(
            retriever, "What about x^4?", 3, rewrite=False,
            history=[{"question": QUESTIONS[0], "answer": "3x²"}],
        )
        self.assertEqual(result.answer, "4x³")
        retriever.search.assert_any_call(query, 3)
        retriever.search.assert_any_call(query, 8)
        rewrite, *answers = self.client.responses.parse.call_args_list
        self.assertEqual(json.loads(rewrite.kwargs["input"])["question"], "What about x^4?")
        for call in answers:
            payload = json.loads(call.kwargs["input"])
            self.assertEqual(payload["question"], question)
            self.assertNotIn("history", payload)

    def test_missing_support_rewrites_once_and_uses_new_evidence(self) -> None:
        retriever = Mock()
        retriever.search.side_effect = [[IRRELEVANT], [RULE]]
        self.client.responses.parse.side_effect = [
            self.reply(supported=False),
            self.reply(supported=True, text="3x²", quote=RULE["text"]),
        ]
        self.client.responses.create.return_value.output_text = QUESTIONS[2]
        question = "Find the gradient function for x cubed."
        result = run_question(retriever, question, 3, history=[], rewrite=False, scope_hint="A Math / Calculus")
        self.assertEqual(result.answer, "3x²")
        retriever.search.assert_any_call(question, 8, search_query=QUESTIONS[2])
        rewrite = json.loads(self.client.responses.create.call_args.kwargs["input"])
        self.assertEqual(rewrite["syllabus_scope"], "A Math / Calculus")
        final_prompt = json.loads(self.client.responses.parse.call_args.kwargs["input"])
        self.assertEqual(final_prompt["question"], question)
        self.client.responses.create.assert_called_once()
        self.assertEqual(self.client.responses.parse.call_count, 2)

    def test_no_repeat_answer_when_rewrite_returns_the_same_evidence(self) -> None:
        retriever = Mock()
        retriever.search.return_value = [IRRELEVANT]
        self.client.responses.parse.return_value = self.reply(supported=False)
        self.client.responses.create.return_value.output_text = "differentiation gradient function"
        result = run_question(retriever, "Find the slope formula.", 3, history=[], rewrite=False)
        self.assertEqual(result, abstained_answer())
        self.client.responses.create.assert_called_once()
        self.client.responses.parse.assert_called_once()

    def test_expanded_search_runs_when_explicit_rewrite_returns_the_same_query(self) -> None:
        retriever = Mock()
        retriever.search.side_effect = [[IRRELEVANT], [IRRELEVANT, RULE]]
        question = "Find the slope formula."
        self.client.responses.create.return_value.output_text = question
        self.client.responses.parse.side_effect = [
            self.reply(supported=False),
            Mock(output_parsed=GroundedAnswer(
                supported=True, answer="Use the power rule.",
                evidence=[{"passage_id":2,"quote":RULE["text"]}],
            )),
        ]

        result = run_question(retriever, question, 3, history=[], rewrite=True)

        self.assertTrue(result.supported)
        retriever.search.assert_any_call(question, 8)
        self.client.responses.create.assert_called_once()

    def test_retry_can_add_a_scoped_starter_passage_when_ranked_hits_do_not_change(self) -> None:
        retriever = Mock()
        retriever.search.return_value = [IRRELEVANT]
        read_starter_passages = Mock(return_value=[RULE])
        self.client.responses.create.return_value.output_text = "differentiate a cubic polynomial"
        self.client.responses.parse.side_effect = [
            self.reply(supported=False), self.reply(supported=True, text="3x²", quote=RULE["text"]),
        ]

        result = run_question(
            retriever, "Find the gradient function for a cubic.", 3, history=[], rewrite=False,
            starter_passages=read_starter_passages,
        )

        self.assertEqual(result.citations, ["[differentiation.pdf, p. 1]"])
        read_starter_passages.assert_called_once_with()
        self.assertEqual(self.client.responses.parse.call_count, 2)
