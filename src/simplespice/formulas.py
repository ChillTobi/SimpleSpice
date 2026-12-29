"""Formulas in netlists: {VCC/2}, .param, and subcircuits with parameters.

ngspice evaluates formulas itself, except in logic parts: their thresholds must be known
before the run, for the step control. So every subcircuit that has formulas in logic parts
is copied for each set of parameters it is used with, with the numbers put in.
"""

from __future__ import annotations

import ast
import math
import operator
import re
from collections.abc import Callable, Iterable

_NUMBER = re.compile(r"(?<![\w.])((?:\d+\.?\d*|\.\d+)(?:e[+-]?\d+)?)([a-zµ]*)", re.I)
_BRACES = re.compile(r"\{([^{}]*)\}")
_PAIR = re.compile(r"(\w+)\s*=\s*(\{[^{}]*\}|[^\s{}]+)")
_OPERATORS = {ast.Add: operator.add, ast.Sub: operator.sub, ast.Mult: operator.mul,
              ast.Div: operator.truediv, ast.Pow: operator.pow}
_FUNCTIONS: dict[str, Callable] = {
    "sqrt": math.sqrt, "exp": math.exp, "ln": math.log, "log": math.log, "log10": math.log10,
    "abs": abs, "min": min, "max": max, "tanh": math.tanh, "pow": pow, "int": int,
    "floor": math.floor, "ceil": math.ceil}

Values = dict[str, float]


def evaluate(text: str, values: Values, number: Callable[[str], float]) -> float:
    """The value of a formula. ValueError if it is wrong or has unknown names."""
    text = _BRACES.sub(r"(\1)", text)
    text = _NUMBER.sub(lambda m: repr(number(m[0])), text).replace("^", "**")
    try:
        tree = ast.parse(text.strip().lower(), mode="eval")
    except SyntaxError:
        raise ValueError(f"{text!r} is not a formula") from None

    def value(node: ast.AST) -> float:
        if isinstance(node, ast.Constant) and isinstance(node.value, (int, float)):
            return float(node.value)
        if isinstance(node, ast.Name):
            if node.id not in values:
                raise ValueError(f"unknown name {node.id!r}")
            return values[node.id]
        if isinstance(node, ast.BinOp) and type(node.op) in _OPERATORS:
            return _OPERATORS[type(node.op)](value(node.left), value(node.right))
        if isinstance(node, ast.UnaryOp) and isinstance(node.op, (ast.USub, ast.UAdd)):
            return value(node.operand) * (-1 if isinstance(node.op, ast.USub) else 1)
        if isinstance(node, ast.Call) and isinstance(node.func, ast.Name) \
                and node.func.id in _FUNCTIONS and not node.keywords:
            return float(_FUNCTIONS[node.func.id](*map(value, node.args)))
        raise ValueError(f"{text!r} is not a formula")

    try:
        result = value(tree.body)
    except (ArithmeticError, TypeError) as exc:
        raise ValueError(f"{text!r}: {exc}") from None
    if isinstance(result, complex) or not math.isfinite(result):
        raise ValueError(f"{text!r} has no value")
    return result


def pairs(text: str) -> list[tuple[str, str]]:
    """The name=value pairs of a line."""
    return [(name.lower(), value) for name, value in _PAIR.findall(text)]


def without_pairs(text: str) -> str:
    return _PAIR.sub("", text)


def parameters(lines: Iterable[str], number: Callable[[str], float],
               known: Values | None = None) -> Values:
    """The values of .param lines, in any order. What has no number is left out."""
    values = dict(known or {})
    todo = [pair for line in lines if line.lower().startswith(".param") for pair in pairs(line)]
    while todo:
        later = []
        for name, text in todo:
            try:
                values[name] = evaluate(text, values, number)
            except ValueError:
                later.append((name, text))
        if len(later) == len(todo):
            break
        todo = later
    return values


def insert(text: str, values: Values, number: Callable[[str], float]) -> str:
    """The text with a number in place of every {formula}."""
    return _BRACES.sub(lambda m: f"{evaluate(m[1], values, number):.12g}", text)
