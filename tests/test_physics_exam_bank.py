"""Regression tests for the offline Physics paper and numeric variants."""

from itertools import product
from random import Random
from unittest import TestCase
from unittest.mock import patch

from teachme.exam_formats import paper_plan
from teachme.exam_models import ExamDefaults
from teachme.exam_papers import generate_paper, science_paper_key
from teachme.physics_exam_bank import TEMPLATES, physics_paper_questions
from teachme.study_models import AutoStudyRequest
from teachme.study_workflow import run_study


class PhysicsExamBankTests(TestCase):
    def test_every_template_combination_has_four_distinct_options(self) -> None:
        for template in TEMPLATES:
            for values in product(*template.values):
                with self.subTest(template=template.prompt, values=values):
                    options = [f"{value:g}" for value in template.calculate(*values)]
                    self.assertEqual(len(set(options)), 4)

    def test_variants_preserve_marks_and_shuffle_options(self) -> None:
        first = physics_paper_questions(Random(11))
        second = physics_paper_questions(Random(12))
        self.assertEqual(len(first), 40)
        self.assertEqual({item.chapter for item in first}, {f"{number:02}" for number in range(1, 21)})
        self.assertEqual(sum(item.difficulty == "application" for item in first), 20)
        self.assertNotEqual({item.prompt for item in first}, {item.prompt for item in second})
        key = science_paper_key("physics", paper_plan("physics", 1), Random(11))
        self.assertGreater(len({item.draft.correct_option for item in key.values()}), 1)
        self.assertTrue(all(len(set(item.draft.options)) == 4 for item in key.values()))

    def test_whole_subject_physics_paper_is_saved_without_openai(self) -> None:
        with patch("teachme.exam_papers.database") as db:
            paper = generate_paper("physics", 1, None, self.fail)
        self.assertEqual((len(paper.questions), paper.max_marks, paper.duration_minutes), (40, 40, 60))
        self.assertNotIn("correct_option", paper.questions[0].model_dump())
        db.return_value.__enter__.return_value.execute.assert_called_once()

    def test_chat_opens_exam_setup_with_prefilled_choices(self) -> None:
        request = AutoStudyRequest(
            action="auto", question="Create a Chemistry exam Paper 2", open_exam_workspace=True,
        )
        with patch("teachme.study_workflow.generate_paper", side_effect=AssertionError("Generated in chat")):
            self.assertEqual(run_study(request), ExamDefaults(subject="chemistry", paper=2))

