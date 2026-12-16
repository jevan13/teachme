"""Deterministic marking for structured local exam answers."""

import ast
import re
import unicodedata
from collections.abc import Callable
from dataclasses import dataclass
from typing import Literal

import sympy
from pydantic import BaseModel, Field

X = sympy.Symbol("x")
BINARY: dict[type[ast.operator], Callable] = {
    ast.Add: lambda a, b: a + b,
    ast.Sub: lambda a, b: a - b,
    ast.Mult: lambda a, b: a * b,
    ast.Div: lambda a, b: a / b,
}
POWER_LIMIT = 12


class LocalRubricPart(BaseModel):
    prompt: str
    marks: int = Field(gt=0)
    kind: Literal["number", "expression", "text", "explanation"]
    accepted: tuple[str, ...]
    tolerance: float = Field(default=0.0, ge=0)
    concepts: tuple[tuple[str, ...], ...] = ()
    case_sensitive: bool = False


@dataclass(frozen=True)
class Problem:
    stem: str
    parts: tuple[LocalRubricPart, ...]


def problem(stem: str, *parts: LocalRubricPart) -> Problem:
    return Problem(stem, parts)


def number(prompt: str, value: int | str, *, tolerance: float = 0) -> LocalRubricPart:
    return LocalRubricPart(prompt=prompt, marks=1, kind="number", accepted=(str(value),), tolerance=tolerance)


def algebra(prompt: str, value: str) -> LocalRubricPart:
    return LocalRubricPart(prompt=prompt, marks=1, kind="expression", accepted=(value,))


def text(prompt: str, *answers: str, case_sensitive: bool = False) -> LocalRubricPart:
    return LocalRubricPart(prompt=prompt, marks=1, kind="text", accepted=answers, case_sensitive=case_sensitive)


def explain(prompt: str, answer: str, *concepts: tuple[str, ...]) -> LocalRubricPart:
    return LocalRubricPart(prompt=prompt, marks=1, kind="explanation", accepted=(answer,), concepts=concepts)


def normalise_text(value: str) -> str:
    value = unicodedata.normalize("NFKC", value).casefold()
    value = value.replace("−", "-").replace("₂", "2").replace("₃", "3")
    return " ".join(re.findall(r"[a-z0-9]+", value))


def _read_expression(node: ast.AST) -> sympy.Expr:
    if isinstance(node, ast.Constant) and type(node.value) in (int, float):
        value = sympy.Rational(str(node.value))
        if abs(value) > 10**10 or value.q > 10**12:
            raise ValueError("Number outside supported range.")
        return value
    if isinstance(node, ast.Name):
        if node.id == "x":
            return X
        if node.id == "pi":
            return sympy.pi
    if isinstance(node, ast.UnaryOp) and isinstance(node.op, (ast.UAdd, ast.USub)):
        value = _read_expression(node.operand)
        return -value if isinstance(node.op, ast.USub) else value
    if isinstance(node, ast.BinOp):
        left = _read_expression(node.left)
        right = _read_expression(node.right)
        if isinstance(node.op, ast.Pow):
            if right.is_Integer is not True or abs(right) > POWER_LIMIT:
                raise ValueError("Only small integer powers are supported.")
            return left**right
        if type(node.op) in BINARY:
            return BINARY[type(node.op)](left, right)
    raise ValueError("Unsupported expression.")


def _expression_cost(node: ast.AST) -> int:
    if isinstance(node, (ast.Constant, ast.Name)):
        return 1
    if isinstance(node, ast.UnaryOp):
        return _expression_cost(node.operand)
    if isinstance(node, ast.BinOp):
        left = _expression_cost(node.left)
        if isinstance(node.op, ast.Pow):
            exponent = node.right
            if isinstance(exponent, ast.UnaryOp) and isinstance(exponent.op, (ast.UAdd, ast.USub)):
                exponent = exponent.operand
            if not isinstance(exponent, ast.Constant) or type(exponent.value) is not int:
                raise ValueError("Only small integer powers are supported.")
            if exponent.value > POWER_LIMIT:
                raise ValueError("Only small integer powers are supported.")
            return left * max(1, exponent.value)
        return left + _expression_cost(node.right)
    raise ValueError("Unsupported expression.")


def parse_written_math(value: str) -> sympy.Expr:
    """Read number and algebra input through a restricted AST, without evaluating code."""
    value = value.translate(str.maketrans({"²": "^2", "³": "^3", "⁴": "^4", "⁻": "-", "−": "-", "×": "*", "÷": "/", "π": "pi"}))
    value = value.strip().casefold().replace(" ", "").replace("^", "**")
    value = re.sub(r"^(?:x|y|f\(x\))=", "", value, count=1)
    if len(value) > 120 or not re.fullmatch(r"[\d.xpi()+*/-]+", value):
        raise ValueError("Unsupported expression.")
    value = re.sub(r"(?<=[0-9)])(?=x|pi|\()", "*", value)
    value = re.sub(r"(?<=x)(?=\(|pi)", "*", value)
    tree = ast.parse(value, mode="eval")
    if sum(1 for _ in ast.walk(tree)) > 48 or _expression_cost(tree.body) > 48:
        raise ValueError("Expression is too complex.")
    result = _read_expression(tree.body)
    if result.has(sympy.zoo, sympy.nan, sympy.oo, -sympy.oo):
        raise ValueError("Expression is undefined.")
    return result


def _text_matches(part: LocalRubricPart, answer: str) -> bool:
    if part.case_sensitive:
        return answer.strip() in part.accepted
    normalised = normalise_text(answer)
    if normalised in {normalise_text(value) for value in part.accepted}:
        return True
    if part.kind != "explanation" or not part.concepts:
        return False
    # Negated versions of a correct claim should not earn a mark.
    if re.search(r"\b(?:not|never|doesnt|doesn t|cannot|can t|no)\b", normalised):
        return False
    padded = f" {normalised} "
    return all(any(f" {normalise_text(phrase)} " in padded for phrase in group) for group in part.concepts)


def matches(part: LocalRubricPart, answer: str) -> bool:
    if part.kind in ("text", "explanation"):
        return _text_matches(part, answer)
    if part.kind == "number":
        answer = re.sub(r"(?<=\d),(?=\d{3}(?:\D|$))", "", answer)
        answer = answer.strip().removesuffix("%")
    try:
        actual = parse_written_math(answer)
        if part.kind == "number" and (actual.free_symbols or actual.is_real is not True):
            return False
        for solution in part.accepted:
            expected = parse_written_math(solution)
            difference = sympy.cancel(actual - expected)
            if difference == 0:
                return True
            if part.kind == "number" and part.tolerance and abs(float(difference)) <= part.tolerance:
                return True
    except (ArithmeticError, SyntaxError, TypeError, ValueError):
        return False
    return False

