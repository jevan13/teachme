"""Assemble and mark original whole-subject written papers locally."""

from random import Random
from string import ascii_lowercase

from teachme.exam_formats import PaperPlan
from teachme.exam_models import ExamPart
from teachme.local_exam_rubrics import LocalRubricPart, Problem, matches
from teachme.local_math_papers import MATH, budget
from teachme.local_science_papers import science_written


def _math_problems(subject: str, plan: PaperPlan, rng: Random) -> list[Problem]:
    factories = list(MATH[subject])
    seen: set[str] = set()
    problems = []
    for slot in plan.slots:
        if slot.kind == "application":
            problems.append(budget(rng))
            continue
        if not factories:
            factories = list(MATH[subject])
        factory = factories.pop(rng.randrange(len(factories)))
        item = factory(rng)
        while item.stem in seen:
            item = factory(rng)
        seen.add(item.stem)
        problems.append(item)
    return problems


def written_questions(
    subject: str, plan: PaperPlan, rng: Random,
) -> list[tuple[str, list[LocalRubricPart]]]:
    problems = _math_problems(subject, plan, rng) if subject in MATH else science_written(subject, rng)
    questions = []
    for slot, item in zip(plan.slots, problems, strict=True):
        parts = item.parts[:slot.marks]
        base, remainder = divmod(slot.marks, len(parts))
        marked = [
            part.model_copy(update={"marks": base + (index < remainder)})
            for index, part in enumerate(parts)
        ]
        questions.append((item.stem, marked))
    return questions


def public_parts(parts: list[LocalRubricPart]) -> list[ExamPart]:
    return [
        ExamPart(id=label, prompt=part.prompt, marks=part.marks, kind=part.kind)
        for label, part in zip(ascii_lowercase, parts, strict=False)
    ]


def mark_parts(
    parts: list[LocalRubricPart], answers: dict[str, str],
) -> tuple[int, list[str]]:
    score = 0
    feedback = []
    for label, part in zip(ascii_lowercase, parts, strict=False):
        answer = answers.get(label)
        earned = part.marks if answer is not None and matches(part, answer) else 0
        if answer is None:
            result = "No answer submitted."
        elif earned:
            result = "Correct."
        else:
            result = f"Expected answer: {part.accepted[0]}"
        feedback.append(f"({label}) {earned}/{part.marks} - {result}")
        score += earned
    return score, feedback

