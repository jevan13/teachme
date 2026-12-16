"""Regression checks for written-paper structure and the exam command."""

from unittest import TestCase
from unittest.mock import patch

from teachme.answer import SupportingExcerpt
from teachme.exam_formats import SUBJECT_PATTERNS, QuestionSlot, paper_plan, requested_subject
from teachme.exam_models import ExamSubjectNeeded
from teachme.exam_papers import DraftBatch, DraftQuestion, ExamVerificationError, validate_batch
from teachme.study_models import AutoStudyRequest, Criterion
from teachme.study_workflow import run_study


class ExamFormatTests(TestCase):
    def test_mathematics_formats(self) -> None:
        for subject, paper, count in (
            ("e-math", 1, 26), ("e-math", 2, 10), ("a-math", 1, 13), ("a-math", 2, 10),
        ):
            with self.subTest(subject=subject, paper=paper):
                plan = paper_plan(subject, paper)
                self.assertEqual((len(plan.slots), plan.max_marks, plan.duration_minutes), (count, 90, 135))
                self.assertFalse(any(slot.optional or slot.kind == "mcq" for slot in plan.slots))
        self.assertEqual(paper_plan("e-math", 2).slots[-1].kind, "application")
        self.assertLessEqual(max(slot.marks for slot in paper_plan("a-math", 1).slots), 10)

    def test_science_formats_and_choice(self) -> None:
        for subject in ("physics", "chemistry", "biology"):
            with self.subTest(subject=subject):
                one, two = paper_plan(subject, 1), paper_plan(subject, 2)
                self.assertEqual((len(one.slots), one.max_marks, one.duration_minutes), (40, 40, 60))
                self.assertTrue(all(slot.kind == "mcq" for slot in one.slots))
                self.assertEqual((two.max_marks, two.duration_minutes), (80, 105))
                compulsory = [slot for slot in two.slots if not slot.optional]
                self.assertEqual(sum(slot.marks for slot in compulsory), 70)
                self.assertEqual(sum(slot.marks for slot in compulsory[-2:]), 20)
                self.assertEqual([slot.marks for slot in two.slots if slot.optional], [10, 10])
                self.assertEqual(compulsory[-1].kind, "data based")
        self.assertEqual(paper_plan("biology", 2).slots[-4].kind, "free response")

    def test_exam_command_clarifies_subject_and_remembers_paper(self) -> None:
        response = run_study(AutoStudyRequest(action="auto", question="Create an exam Paper 2"))
        self.assertIsInstance(response, ExamSubjectNeeded)
        self.assertEqual(response.paper, 2)
        with patch("teachme.study_workflow.generate_paper", return_value="planned") as generate:
            self.assertEqual(run_study(AutoStudyRequest(
                action="auto", question="Additional Mathematics", pending_exam_paper=2,
            )), "planned")
        self.assertEqual(generate.call_args.args[:3], ("a-math", 2, None))
        self.assertIsNone(requested_subject("Physics and Chemistry", None))
        self.assertEqual(len(SUBJECT_PATTERNS), 5)

    def test_paper_validation_rejects_incorrect_rubric_weights(self) -> None:
        slot = QuestionSlot(1, "Section A", "structured", 6)
        passages = {1: [{"passage_id": 1, "citation": "[notes, p. 1]", "text": "Forces act on objects."}]}
        question = DraftQuestion(
            number=1, prompt="Explain how a force acts on an object.", options=[], correct_option=None,
            model_answer="A force can change its motion.",
            criteria=[Criterion(description="Explains the change in motion.", marks=3)],
            evidence=[SupportingExcerpt(passage_id=1, quote="Forces act on objects.")],
        )
        with self.assertRaisesRegex(ExamVerificationError, "rubric marks"):
            validate_batch(DraftBatch(questions=[question]), (slot,), passages, set())
        question.criteria[0].marks = 6
        self.assertEqual(validate_batch(DraftBatch(questions=[question]), (slot,), passages, set())[1].citations,
                         ["[notes, p. 1]"])

