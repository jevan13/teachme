"""Regression checks for written-paper structure and the exam command."""

from unittest import TestCase
from unittest.mock import patch

from teachme.answer import SupportingExcerpt
from teachme.exam_formats import (
    SUBJECT_PATTERNS,
    QuestionSlot,
    paper_plan,
    requested_subject,
)
from teachme.exam_models import ExamSubjectNeeded
from teachme.exam_papers import (
    DraftBatch,
    DraftQuestion,
    ExamVerificationError,
    WrittenBatch,
    WrittenDraft,
    generate_batch,
    mark_written,
    validate_batch,
)
from teachme.study_models import (
    AutoStudyRequest,
    AwardDraft,
    Criterion,
    QuizVerification,
)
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

    def test_rejected_exam_batch_is_split_without_accepting_unverified_questions(self) -> None:
        slots = tuple(QuestionSlot(number, "A", "structured", 1) for number in (1, 2))
        passages = [{"passage_id": 1, "citation": "[notes, p. 1]", "text": "A force can change motion."}]
        checks = []
        previous_stems = []

        def model_step(schema, instructions, content):
            numbers = [slot["number"] for slot in content["slots"]]
            self.assertEqual(content["chapter_passages"], {"03": passages})
            if schema is QuizVerification:
                checks.append(numbers)
                return QuizVerification(approved=len(numbers) == 1, reason="Recheck these questions separately.")
            previous_stems.append(content["previous_question_stems"])
            return DraftBatch(questions=[DraftQuestion(
                number=number, prompt=f"Describe an effect of a force in setup {number}.", options=[],
                correct_option=None, model_answer="It can change motion.",
                criteria=[Criterion(description="Identifies a change in motion.", marks=1)],
                evidence=[SupportingExcerpt(passage_id=1, quote="A force can change motion.")],
            ) for number in numbers])

        accepted = generate_batch(model_step, "Physics", {"03": "Dynamics"}, slots, [("03", passages)] * 2, set())

        self.assertEqual(set(accepted), {1, 2})
        self.assertEqual(checks, [[1, 2], [1, 2], [1], [2]])
        self.assertEqual(previous_stems[-1], ["describe an effect of a force in setup 1."])

    def test_written_marker_retries_an_invalid_submission_quote(self) -> None:
        written = [{"number": 9, "submission": "The average speed is 7.85 m/s.",
                    "criteria": [{"description": "Computes the average speed.", "marks": 1}]}]
        marking_feedback = []

        def model_step(schema, instructions, content):
            if schema is QuizVerification:
                return QuizVerification(approved=True, reason="The submission supports the mark.")
            marking_feedback.append(content.get("verification_feedback"))
            quote = "7.85 m/s" if marking_feedback[-1] else "7.85 metres per second"
            return WrittenBatch(answers=[WrittenDraft(number=9, awards=[AwardDraft(
                criterion_number=1, marks=1, feedback="Correct speed.", submission_quote=quote,
            )])])

        self.assertEqual(mark_written(model_step, written), {9: (1, ["1/1 - Correct speed."])})
        self.assertIsNone(marking_feedback[0])
        self.assertIn("Question 9, criterion 1", marking_feedback[1])

