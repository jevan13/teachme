"""Regression tests for grounded average-velocity questions and quizzes."""

import json
from unittest import TestCase
from unittest.mock import MagicMock, Mock, patch
from uuid import uuid4

from teachme.answer import GroundedAnswer, SupportingExcerpt, abstained_answer
from teachme.study_models import ExamRequest, StoredQuiz, TutorRequest
from teachme.study_workflow import run_study
from teachme.velocity_practice import average_velocity_quiz, grade_velocity_submission

TOPIC = "Average velocity using displacement and time"


class AverageVelocityQuizTests(TestCase):
    def test_calculation_prioritizes_scoped_formula_and_preserves_student_question(self) -> None:
        question = "I walked 20 m east in 4 s. What was my average velocity?"
        formula = "Velocity is displacement divided by elapsed time."
        speed_hit = {"source": "speed.pdf", "page": 1, "text": "Average speed is distance divided by time.", "score": 0.95}
        formula_hit = {"source": "kinematics.pdf", "page": 2, "text": formula, "score": 0.8}
        retriever = Mock()
        retriever.search.side_effect = [[speed_hit, formula_hit], [speed_hit, {**formula_hit, "score": 0.4}]]
        client = MagicMock()
        parse = client.__enter__.return_value.responses.parse
        parse.return_value.output_parsed = GroundedAnswer(
            supported=True, answer="5 m/s east", evidence=[SupportingExcerpt(passage_id=1, quote=formula)],
        )
        with (
            patch("teachme.study_workflow.retriever_for", return_value=retriever) as search,
            patch("teachme.question_workflow.create_client", return_value=client),
        ):
            result = run_study(TutorRequest(
                action="ask", question=question, collection="sec-2027-physics", chapter="02", top_k=2,
            ))

        keyword_scope, general_scope = [call.args[0] for call in search.call_args_list]
        self.assertEqual((keyword_scope.mode, general_scope.mode), ("keyword", "hybrid"))
        self.assertEqual((keyword_scope.collection, keyword_scope.chapter), ("sec-2027-physics", "02"))
        prompt = json.loads(parse.call_args.kwargs["input"])
        self.assertEqual(prompt["question"], question)
        self.assertEqual([passage["text"] for passage in prompt["passages"]], [formula, speed_hit["text"]])
        self.assertEqual(result.answer, "5 m/s east")
        self.assertEqual(result.citations, ["[kinematics.pdf, p. 2]"])

    def test_calculation_with_no_scoped_formula_uses_normal_tutor(self) -> None:
        retriever = Mock()
        retriever.search.return_value = [
            {"source": "speed.pdf", "page": 1, "text": "Average speed is distance divided by time.", "score": 1.0},
        ]
        with (
            patch("teachme.study_workflow.retriever_for", return_value=retriever),
            patch("teachme.study_workflow.run_question", return_value=abstained_answer()) as tutor,
        ):
            result = run_study(TutorRequest(action="ask", question="How do I work out my average velocity?"))

        self.assertIsNone(tutor.call_args.kwargs["priority_passage"])
        self.assertFalse(result.supported)

    def test_exact_topic_uses_formula_from_selected_chapter(self) -> None:
        retriever = Mock()
        retriever.search.return_value = [
            {
                "source": "kinematics.pdf",
                "page": 2,
                "text": "Speed is distance ÷ time, velocity is displacement ÷ time.",
                "score": 1.0,
            }
        ]
        request = ExamRequest(
            action="start_quiz",
            topic=TOPIC,
            collection="sec-2027-physics",
            chapter="02",
        )
        with (
            patch("teachme.study_workflow.retriever_for", return_value=retriever) as search,
            patch("teachme.study_workflow.model_step") as model,
            patch("teachme.study_workflow.save_quiz", return_value=uuid4()) as save,
        ):
            result = run_study(request)

        scoped_request = search.call_args.args[0]
        self.assertEqual(scoped_request.collection, request.collection)
        self.assertEqual(scoped_request.chapter, request.chapter)
        self.assertEqual(scoped_request.mode, "keyword")
        model.assert_not_called()
        self.assertEqual(result.max_marks, 2)
        self.assertIn("60 m east in 12 s", result.question)
        self.assertNotIn("5 m/s east", result.question)
        stored_quiz = save.call_args.args[0]
        self.assertIn("5 m/s east", stored_quiz.draft.model_answer)
        self.assertEqual(stored_quiz.citations, ["[kinematics.pdf, p. 2]"])

    def test_speed_formula_does_not_ground_velocity(self) -> None:
        passage = {
            "passage_id": 1,
            "citation": "[kinematics.pdf, p. 2]",
            "text": "Average speed is distance travelled divided by elapsed time.",
        }
        self.assertIsNone(average_velocity_quiz(TOPIC, [passage]))

    def test_formula_question_and_quiz_hint_reuse_verified_evidence(self) -> None:
        retriever = Mock()
        retriever.search.return_value = [
            {
                "source": "kinematics.pdf",
                "page": 2,
                "text": "Velocity is displacement divided by elapsed time.",
                "score": 1.0,
            }
        ]
        source = "[kinematics.pdf, p. 2]"
        with (
            patch("teachme.study_workflow.retriever_for", return_value=retriever),
            patch("teachme.study_workflow.run_question") as general_tutor,
            patch(
                "teachme.study_workflow.load_quiz_context",
                return_value=("Calculate the cyclist's average velocity.", "average_velocity", [source]),
            ),
        ):
            formula = run_study(TutorRequest(
                action="ask",
                question="What is the formula for velocity in terms of displacement and time?",
            ))
            hint = run_study(TutorRequest(
                action="ask",
                question="What formula should I use here?",
                quiz_id=uuid4(),
            ))

        general_tutor.assert_not_called()
        self.assertIn("displacement divided by elapsed time", formula.answer)
        self.assertEqual(formula.citations, [source])
        self.assertIn("displacement divided by elapsed time", hint.answer)
        self.assertNotIn("5 m/s", hint.answer)
        self.assertEqual(hint.citations, [source])

    def test_short_submissions_are_marked_without_a_model(self) -> None:
        draft = average_velocity_quiz(TOPIC, [{
            "passage_id": 1,
            "citation": "[kinematics.pdf, p. 2]",
            "text": "Average velocity is displacement divided by elapsed time.",
        }])
        assert draft is not None
        quiz = StoredQuiz(draft=draft, citations=["[kinematics.pdf, p. 2]"], practice_kind="average_velocity")
        for submission, expected in (
            ("5 m/s", 1),
            ("5 m/s east", 2),
            ("5 m s⁻¹ east", 2),
            ("east", 1),
            ("4 m/s west", 0),
        ):
            with self.subTest(submission=submission):
                grade = grade_velocity_submission(uuid4(), quiz, submission)
                assert grade is not None
                self.assertEqual((grade.marks, grade.max_marks), (expected, 2))
        self.assertIsNone(grade_velocity_submission(uuid4(), quiz, "I divided 60 by 12."))
