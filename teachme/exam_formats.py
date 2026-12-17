"""Written-paper blueprints based on the SEAB 2027 SEC G3 schemes of assessment."""

import json
import re
from dataclasses import dataclass
from functools import lru_cache
from pathlib import Path
from typing import Literal

from teachme.exam_models import ExamPart, PaperQuestion

CURRICULUM = Path(__file__).resolve().parent.parent / "data" / "sec-g3-2027" / "curriculum.json"
EXAM_COMMAND = re.compile(
    r"^(?:please\s+)?(?:(?:can|could|would)\s+you\s+)?"
    r"(?:create|generate|make|set|start)\b[^.!?]*\b(?:exam(?:ination)?|(?:mock|practice) paper)\b",
    re.IGNORECASE,
)
PAPER_NUMBER = re.compile(r"\bpaper\s+(\d+|one|two|three)\b", re.IGNORECASE)
SUBJECT_PATTERNS = {
    "a-math": r"\b(?:additional math(?:ematics)?s?|a[\s-]*maths?|k341|4049)\b",
    "e-math": r"\b(?:e[\s-]*maths?|elementary math(?:ematics)?s?|math(?:ematics)?s?|k310|4052)\b",
    "physics": r"\b(?:physics|k323|6091)\b",
    "chemistry": r"\b(?:chemistry|chem|k324|6092)\b",
    "biology": r"\b(?:biology|bio|k325|6093)\b",
}


@dataclass(frozen=True)
class QuestionSlot:
    number: int
    section: str
    kind: Literal["mcq", "short answer", "structured", "data based", "free response", "application"]
    marks: int
    optional: bool = False

    def to_question(self, prompt: str, options: list[str], parts: list[ExamPart]) -> PaperQuestion:
        return PaperQuestion(
            number=self.number, section=self.section, kind=self.kind,
            marks=self.marks, optional=self.optional, prompt=prompt, options=options, parts=parts,
        )


@dataclass(frozen=True)
class PaperPlan:
    duration_minutes: int
    slots: tuple[QuestionSlot, ...]
    instructions: tuple[str, ...]

    @property
    def description(self) -> str:
        count = len(self.slots)
        optional = sum(slot.optional for slot in self.slots)
        if optional:
            return f"Answer {count - optional + 1} of {count} written questions"
        if self.slots[0].kind == "mcq":
            return f"{count} multiple-choice questions"
        if self.slots[0].kind == "short answer":
            return f"{count} short-answer questions"
        return f"{count} written questions"

    @property
    def max_marks(self) -> int:
        compulsory = sum(slot.marks for slot in self.slots if not slot.optional)
        return compulsory + max((slot.marks for slot in self.slots if slot.optional), default=0)


@lru_cache(maxsize=1)
def curriculum() -> dict:
    return json.loads(CURRICULUM.read_text(encoding="utf-8"))


def requested_subject(message: str, selected: str | None) -> str | None:
    matches = [subject for subject, pattern in SUBJECT_PATTERNS.items() if re.search(pattern, message, re.I)]
    if "a-math" in matches and "e-math" in matches:
        # The unqualified word Mathematics inside Additional Mathematics refers to A Math.
        explicit_e_math = re.search(r"\b(?:e[\s-]*maths?|elementary|k310|4052)\b", message, re.I)
        if not explicit_e_math:
            matches.remove("e-math")
    if matches:
        return matches[0] if len(matches) == 1 else None
    prefix = "sec-2027-"
    key = (selected or "").removeprefix(prefix)
    return key if selected and selected.startswith(prefix) and key in SUBJECT_PATTERNS else None


def requested_paper(message: str, default: int = 1) -> int:
    match = PAPER_NUMBER.search(message)
    if match is None:
        return default
    value = match[1].casefold()
    return {"one": 1, "two": 2, "three": 3}[value] if value.isalpha() else int(value)


def paper_plan(subject: str, paper: int) -> PaperPlan:
    if subject not in SUBJECT_PATTERNS or paper not in (1, 2):
        raise ValueError("Choose written Paper 1 or Paper 2 for a supported subject.")
    if subject in ("physics", "chemistry", "biology"):
        reference = ("Use the periodic table in the syllabus if needed.",) if subject == "chemistry" else ()
        if paper == 1:
            return PaperPlan(
                60,
                tuple(QuestionSlot(number, "Multiple choice", "mcq", 1) for number in range(1, 41)),
                ("Answer all 40 questions. Choose one option per question.", *reference),
            )
        slots = [
            QuestionSlot(number, "Section A", "structured", marks)
            for number, marks in enumerate((6, 6, 7, 7, 8, 8, 8), 1)
        ]
        next_kind = "free response" if subject == "biology" else "structured"
        slots += [
            QuestionSlot(8, "Section A", next_kind, 10),
            QuestionSlot(9, "Section A", "data based", 10),
            QuestionSlot(10, "Section B", "free response", 10, optional=True),
            QuestionSlot(11, "Section B", "free response", 10, optional=True),
        ]
        return PaperPlan(
            105, tuple(slots),
            ("Answer all of Section A (70 marks) and one question from Section B (10 marks).", *reference),
        )

    if subject == "a-math":
        marks = (4, 4, 5, 5, 6, 6, 7, 7, 8, 8, 10, 10, 10) if paper == 1 else (6, 7, 8, 8, 9, 9, 10, 10, 11, 12)
    else:
        marks = (2,) * 8 + (3,) * 6 + (4,) * 6 + (5,) * 4 + (6,) * 2 if paper == 1 else (7, 7, 8, 8, 9, 9, 10, 10, 10, 12)
    slots = []
    for number, points in enumerate(marks, 1):
        kind = "structured"
        if subject == "e-math" and paper == 1:
            kind = "short answer"
        if subject == "e-math" and paper == 2 and number == len(marks):
            kind = "application"
        slots.append(QuestionSlot(number, "Written questions", kind, points))
    return PaperPlan(
        135, tuple(slots),
        ("Answer all questions and show essential working. An approved calculator may be used.",),
    )

