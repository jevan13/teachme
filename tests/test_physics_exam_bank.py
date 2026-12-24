"""Regression tests for the offline Physics paper and numeric variants."""

from itertools import product
from random import Random
from unittest import TestCase

from teachme.exam_formats import paper_plan
from teachme.exam_papers import science_paper_key
from teachme.physics_exam_bank import TEMPLATES, physics_paper_questions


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

