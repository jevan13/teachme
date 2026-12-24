"""Regression tests for automatic routing in the study graph."""

from unittest import TestCase
from unittest.mock import patch
from uuid import uuid4

from teachme.answer import AnswerResult
from teachme.study_models import (
    AutoStudyRequest,
    ClarificationResult,
    ExamRequest,
    QuizResult,
    RouteDecision,
)
from teachme.study_routing import rule_based_route
from teachme.study_workflow import run_study


class AutoStudyRoutingTests(TestCase):
    def test_clear_intents_are_classified_locally(self) -> None:
        for message, intent, topic in (
            ("Quiz me on average velocity", "start_quiz", "average velocity"),
            ("Could you test me on kinematics, please?", "start_quiz", "kinematics"),
            ("Explain photosynthesis for my test.", "ask", None),
            ("What is osmosis?", "ask", None),
            ("Give me a hint for this question", "hint", None),
            ("Average velocity", "ask", None),
        ):
            with self.subTest(message=message):
                decision = rule_based_route(AutoStudyRequest(action="auto", question=message))
                self.assertEqual(decision, RouteDecision(intent=intent, topic=topic))

    def test_missing_quiz_topic_is_clarified_without_a_model(self) -> None:
        with patch("teachme.study_workflow.model_step") as model:
            result = run_study(AutoStudyRequest(action="auto", question="Quiz me"))
        self.assertIsInstance(result, ClarificationResult)
        self.assertEqual(result.reason, "quiz_topic")
        model.assert_not_called()

    def test_topic_reply_uses_current_filters_and_generates_quiz(self) -> None:
        scope = {"collection": "sec-2027-physics", "chapter": "02", "mode": "keyword"}
        quiz_id = uuid4()
        with (
            patch("teachme.study_workflow.retriever_for") as retriever,
            patch("teachme.study_workflow.save_quiz", return_value=quiz_id),
        ):
            retriever.return_value.search.return_value = [{
                "source": "physics.pdf",
                "page": 1,
                "text": "Velocity is displacement divided by elapsed time.",
                "score": 1,
            }]
            actual = run_study(AutoStudyRequest(
                action="auto", question="average velocity", awaiting_quiz_topic=True, **scope,
            ))
        routed = retriever.call_args.args[0]
        self.assertIsInstance(routed, ExamRequest)
        self.assertEqual((routed.collection, routed.chapter, routed.mode), tuple(scope.values()))
        self.assertEqual(routed.top_k, 6)
        self.assertEqual(actual.quiz_id, quiz_id)

    def test_hint_requires_a_quiz_and_uses_hint_only_for_general_tutor(self) -> None:
        question = "What formula should I use here?"
        missing = run_study(AutoStudyRequest(action="auto", question=question))
        self.assertEqual(missing.reason, "active_quiz")

        quiz_id = uuid4()
        result = AnswerResult(supported=True, answer="Begin with the given values.", citations=[])
        with (
            patch("teachme.study_workflow.load_quiz_context", return_value=("Find x.", None, [])),
            patch("teachme.study_workflow.retriever_for"),
            patch("teachme.study_workflow.run_question", return_value=result) as answer,
        ):
            self.assertEqual(
                run_study(AutoStudyRequest(action="auto", question=question, quiz_id=quiz_id)),
                result,
            )
        self.assertTrue(answer.call_args.kwargs["hint_only"])
        self.assertEqual(answer.call_args.kwargs["history"][-1]["answer"], "Find x.")

    def test_ordinary_ask_does_not_use_active_quiz_as_hint_context(self) -> None:
        result = AnswerResult(supported=True, answer="Osmosis is the movement of water.", citations=[])
        with (
            patch("teachme.study_workflow.load_quiz_context") as quiz_context,
            patch("teachme.study_workflow.retriever_for"),
            patch("teachme.study_workflow.run_question", return_value=result) as answer,
        ):
            self.assertEqual(run_study(AutoStudyRequest(
                action="auto", question="Explain osmosis", quiz_id=uuid4(),
            )), result)
        quiz_context.assert_not_called()
        self.assertFalse(answer.call_args.kwargs["hint_only"])

    def test_contextual_quiz_passes_history_to_classifier(self) -> None:
        history = [{"question": "Explain average velocity", "answer": "Use displacement and time."}]
        with (
            patch("teachme.study_workflow.model_step", return_value=RouteDecision(
                intent="start_quiz", topic="average velocity",
            )) as model,
            patch("teachme.study_workflow.retriever_for") as retriever,
            patch("teachme.study_workflow.save_quiz", return_value=uuid4()),
        ):
            retriever.return_value.search.return_value = [{
                "source": "physics.pdf",
                "page": 1,
                "text": "Velocity is displacement divided by elapsed time.",
                "score": 1,
            }]
            result = run_study(AutoStudyRequest(
                action="auto", question="Can you test me on what we just covered?",
                collection="sec-2027-physics", chapter="02", history=history,
            ))
        self.assertIsInstance(result, QuizResult)
        self.assertEqual(model.call_args.args[0], RouteDecision)
        self.assertEqual(model.call_args.args[2]["history"], history)
        request = retriever.call_args.args[0]
        self.assertEqual(
            (request.topic, request.collection, request.chapter),
            ("average velocity", "sec-2027-physics", "02"),
        )

