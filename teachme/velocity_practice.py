"""Ground a reusable average-velocity calculation in retrieved study notes."""

import re
from collections.abc import Sequence
from decimal import Decimal
from unicodedata import normalize
from uuid import UUID

from teachme.answer import SupportingExcerpt
from teachme.prompting import PromptPassage
from teachme.study_models import (
    Criterion,
    CriterionFeedback,
    MarkResult,
    QuizDraft,
    StoredQuiz,
)

AVERAGE_VELOCITY_TOPIC = re.compile(
    r"(?:calculat(?:e|ing)\s+)?(?:the\s+)?average\s+velocity"
    r"(?:\s+(?:using|from|given)\s+(?:the\s+)?displacement\s+and\s+"
    r"(?:elapsed\s+)?time)?[.!?]?",
    re.IGNORECASE,
)
AVERAGE_VELOCITY_PRACTICE = "average_velocity"
AVERAGE_VELOCITY_MENTION = re.compile(r"\baverage\s+velocity\b", re.IGNORECASE)
DISPLACEMENT_METRES = 60
ELAPSED_SECONDS = 12
DIRECTION = "east"
VELOCITY = Decimal(DISPLACEMENT_METRES) / ELAPSED_SECONDS
DIRECTION_WORD = r"(?:east|west|north|south)(?:ward(?:s)?)?"
SIMPLE_SUBMISSION = re.compile(
    rf"(?P<number>[+-]?\d+(?:\.\d+)?)\s*"
    rf"(?P<unit>m\s*/\s*s|m\s+s\s*\^?\s*-1|m(?:etre|eter)s?\s+per\s+second)?"
    rf"(?:\s*[,;]?\s*(?:toward(?:s)?\s+(?:the\s+)?)?(?P<direction>{DIRECTION_WORD}))?\s*[.!]?",
    re.IGNORECASE,
)
DIRECTION_ONLY = re.compile(rf"(?P<direction>{DIRECTION_WORD})[.!]?", re.IGNORECASE)
VELOCITY_FORMULA_QUESTION = re.compile(
    r"(?:what is (?:the )?(?:formula|equation) for|how (?:do i|do you|can i) calculate)"
    r"\s+(?:the\s+)?(?:average\s+)?velocity"
    r"(?:\s+(?:in terms of|using|from|given)\s+(?:the\s+)?displacement\s+and\s+"
    r"(?:elapsed\s+)?time)?[?!.]?",
    re.IGNORECASE,
)
QUIZ_HINT = re.compile(
    r"\b(?:hint|formula)\b.*\b(?:here|this (?:question|quiz|problem))\b"
    r"|^(?:(?:can|could) (?:i have|you give me) )?(?:a )?hint[?!.]?$",
    re.IGNORECASE,
)
VELOCITY_FORMULA_QUERY = (
    '"velocity is displacement" OR "velocity is total displacement" OR '
    '"displacement divided by elapsed time" OR "velocity displacement time"'
)
VELOCITY_FORMULA = re.compile(
    r"(?<!instantaneous\s)\b(?:average\s+)?velocity\s*(?:is\s+|=\s*)"
    r"(?:total\s+)?displacement\s*(?:[/÷]\s*|divided\s+by\s+)"
    r"(?:the\s+)?(?:(?:total|elapsed)\s+)?time(?:\s+taken)?\b",
    re.IGNORECASE,
)


def find_velocity_evidence(passages: Sequence[PromptPassage]) -> SupportingExcerpt | None:
    for passage in passages:
        if formula := VELOCITY_FORMULA.search(passage["text"]):
            return SupportingExcerpt(passage_id=passage["passage_id"], quote=formula.group())
    return None


def average_velocity_quiz(topic: str, passages: Sequence[PromptPassage]) -> QuizDraft | None:
    """Build a self-contained question only when the correct formula is in scope."""
    if not AVERAGE_VELOCITY_TOPIC.fullmatch(topic.strip()):
        return None
    evidence = find_velocity_evidence(passages)
    if evidence is None:
        return None

    return QuizDraft(
        question=(
            f"A cyclist has a displacement of {DISPLACEMENT_METRES} m {DIRECTION} in {ELAPSED_SECONDS} s. "
            "Calculate the cyclist's average velocity, including its direction."
        ),
        model_answer=(
            f"Average velocity = displacement ÷ elapsed time = "
            f"{DISPLACEMENT_METRES} m ÷ {ELAPSED_SECONDS} s = {VELOCITY:g} m/s {DIRECTION}."
        ),
        criteria=[
            Criterion(description=f"Gives the correct magnitude and unit, {VELOCITY:g} m/s.", marks=1),
            Criterion(description=f"Gives the direction as {DIRECTION}.", marks=1),
        ],
        evidence=[evidence],
    )


def grade_velocity_submission(quiz_id: UUID, quiz: StoredQuiz, submission: str) -> MarkResult | None:
    """Grade short velocity answers exactly, leaving worked explanations to the marker."""
    if quiz.practice_kind != AVERAGE_VELOCITY_PRACTICE:
        return None

    text = normalize("NFKC", submission).replace("−", "-").strip()
    magnitude_mark = 0
    match = SIMPLE_SUBMISSION.fullmatch(text)
    if match:
        number = Decimal(match["number"])
        magnitude_mark = int(number == VELOCITY and match["unit"] is not None)
        direction = match["direction"] if number > 0 else None
    else:
        match = DIRECTION_ONLY.fullmatch(text)
        if match is None:
            return None
        direction = match["direction"]
    direction_mark = int(bool(direction and direction.casefold().startswith(DIRECTION)))

    magnitude_criterion, direction_criterion = quiz.draft.criteria
    return MarkResult(
        quiz_id=quiz_id,
        marks=magnitude_mark + direction_mark,
        max_marks=magnitude_criterion.marks + direction_criterion.marks,
        criteria=[
            CriterionFeedback(
                criterion=magnitude_criterion.description,
                marks=magnitude_mark,
                max_marks=magnitude_criterion.marks,
                feedback=(
                    "Correct magnitude and unit." if magnitude_mark
                    else f"Use displacement divided by time to get {VELOCITY:g} m/s."
                ),
            ),
            CriterionFeedback(
                criterion=direction_criterion.description,
                marks=direction_mark,
                max_marks=direction_criterion.marks,
                feedback=(
                    "Correct direction." if direction_mark
                    else f"Include the direction of the displacement, {DIRECTION}."
                ),
            ),
        ],
        model_answer=quiz.draft.model_answer,
        citations=quiz.citations,
    )
