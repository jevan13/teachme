"""Regression checks for all local paper variants and their structured rubrics."""

from itertools import product
from random import Random
from unittest import TestCase
from unittest.mock import patch

from teachme.exam_formats import paper_plan
from teachme.exam_papers import SavedExam, generate_paper, mark_exam, written_paper_key
from teachme.local_exam_rubrics import algebra, explain, matches, number, text
from teachme.science_exam_banks import BIOLOGY_TEMPLATES, CHEMISTRY_TEMPLATES

SUBJECTS = ("physics", "chemistry", "biology", "e-math", "a-math")


class LocalExamTests(TestCase):
    def test_all_whole_subject_papers_generate_and_mark_without_a_model(self) -> None:
        for subject in SUBJECTS:
            for paper_number in (1, 2):
                with self.subTest(subject=subject, paper=paper_number), patch("teachme.exam_papers.database") as db:
                    plan = paper_plan(subject, paper_number)
                    execute = db.return_value.__enter__.return_value.execute
                    paper = generate_paper(subject, paper_number, None, self.fail)
                    execute.assert_called_once()
                    self.assertEqual(len(paper.questions), len(plan.slots))
                    self.assertEqual(paper.duration_minutes, plan.duration_minutes)
                    saved = SavedExam.model_validate(execute.call_args.args[1][1].obj)
                    answers = {}
                    for question in paper.questions:
                        item = saved.key[question.number]
                        self.assertNotIn("correct_option", question.model_dump())
                        self.assertTrue(all("accepted" not in part.model_dump() for part in question.parts))
                        if question.optional and question.number == 11:
                            continue
                        if question.options:
                            self.assertEqual(len(set(question.options)), 4)
                            answers[question.number] = item.draft.correct_option
                        else:
                            self.assertEqual(sum(part.marks for part in question.parts), question.marks)
                            answers[question.number] = {
                                view.id: rubric.accepted[0]
                                for view, rubric in zip(question.parts, item.parts, strict=True)
                            }
                    self.assertEqual(plan.max_marks, paper.max_marks)
                    execute.return_value.fetchone.return_value = (
                        saved.model_dump(mode="json"), None, None,
                    )
                    grade = mark_exam(paper.exam_id, answers, self.fail)
                    self.assertEqual(grade.marks, paper.max_marks)

    def test_mcq_parameter_combinations_have_four_distinct_options(self) -> None:
        for template in CHEMISTRY_TEMPLATES + BIOLOGY_TEMPLATES:
            for parameters in product(*template.values):
                with self.subTest(template=template.prompt, parameters=parameters):
                    self.assertEqual(len({f"{value:g}" for value in template.calculate(*parameters)}), 4)

    def test_e_math_application_and_science_data_keep_their_slots(self) -> None:
        for subject in SUBJECTS[:4]:
            with self.subTest(subject=subject):
                plan = paper_plan(subject, 2)
                key = written_paper_key(subject, plan, Random(7))
                number = next(slot.number for slot in plan.slots if slot.kind in ("application", "data based"))
                self.assertIn("budget" if subject == "e-math" else "|", key[number].draft.prompt)

    def test_local_rubrics_accept_equivalents_and_reject_unsupported_input(self) -> None:
        self.assertTrue(matches(algebra("", "2*x+6"), "2(x+3)"))
        self.assertTrue(matches(number("", "0.75"), "3/4"))
        self.assertTrue(matches(number("", "1.52", tolerance=0.005), "1.522"))
        self.assertFalse(matches(number("", "-5"), "5"))
        self.assertFalse(matches(number("", "1"), "x"))
        self.assertFalse(matches(algebra("", "1"), "1/0"))
        self.assertFalse(matches(algebra("", "1"), "__import__('os')"))
        self.assertFalse(matches(algebra("", "1"), "(((x+1)^12)^12)^12"))
        self.assertFalse(matches(text("", "tt", case_sensitive=True), "TT"))
        rubric = explain("", "The surface area increases.", ("larger surface area",))
        self.assertTrue(matches(rubric, "There is a larger surface area."))
        self.assertFalse(matches(rubric, "There is not a larger surface area."))
