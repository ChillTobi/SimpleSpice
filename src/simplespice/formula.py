"""Math with signals: formulas such as "V(in)-V(out)" or "rms(I(R1))".

A small parser of its own, so that a formula from a file can do nothing but calculate. The unit
follows from the units of the signals: V times A is W.
"""

from __future__ import annotations

import re
from collections.abc import Callable
from dataclasses import dataclass

import numpy as np

from .simulate import Result, Signal

Units = tuple[float, float, float]              # exponents of V, A and s
ONE: Units = (0, 0, 0)
NAMES = {(1, 0, 0): "V", (0, 1, 0): "A", (1, 1, 0): "W", (1, -1, 0): "Ω", (-1, 1, 0): "S",
         (1, 1, 1): "J", (0, 1, 1): "C", (0, 0, 1): "s", (0, 0, -1): "Hz", (1, -1, 1): "H",
         (-1, 1, 1): "F", ONE: ""}
UNITS = {"voltage": (1, 0, 0), "current": (0, 1, 0), "power": (1, 1, 0)}
FACTORS = {"f": 1e-15, "p": 1e-12, "n": 1e-9, "u": 1e-6, "µ": 1e-6, "μ": 1e-6, "m": 1e-3,
           "k": 1e3, "meg": 1e6, "g": 1e9, "t": 1e12}
TOKEN = re.compile(r"""\s*(?:
    (?P<number>(?:\d+\.?\d*|\.\d+)(?:e[+-]?\d+)?)(?P<suffix>[a-zµμ]*)
  | (?P<quoted>"[^"]*")
  | (?P<name>[a-z_µ][\w.$+\-#]*(?<![+\-])(?=\s*\()|[a-z_][\w.$#]*)
  | (?P<op>\*\*|<=|>=|[-+*/^(),<>])
)""", re.I | re.X)
MAX_LENGTH, MAX_DEPTH = 500, 50


class FormulaError(ValueError):
    pass


@dataclass
class Formula:
    name: str                       # of the new signal
    text: str


@dataclass
class _Value:
    y: np.ndarray | complex
    units: Units | None = ONE       # None: a mix without a name
    label: str = ""                 # dB and degrees


# name: (what the dialog shows, explanation)
FUNCTIONS = {
    "abs": ("abs(x)", "Size, without the sign"),
    "sqrt": ("sqrt(x)", "Square root"),
    "exp": ("exp(x)", "e to the power of x"),
    "ln": ("ln(x)", "Natural logarithm"),
    "log10": ("log10(x)", "Logarithm to the base 10"),
    "sin": ("sin(x)", "Sine, x in radians"),
    "cos": ("cos(x)", "Cosine, x in radians"),
    "tan": ("tan(x)", "Tangent, x in radians"),
    "atan": ("atan(x)", "Arc tangent, in radians"),
    "min": ("min(x, y)", "The smaller one at every time"),
    "max": ("max(x, y)", "The larger one at every time"),
    "avg": ("avg(x)", "Mean over the whole time"),
    "rms": ("rms(x)", "RMS value over the whole time"),
    "mean": ("mean(x, 1m)", "Moving mean over the last 1 ms"),
    "d": ("d(x)", "Slope: the derivative with respect to time"),
    "int": ("int(x)", "Integral over time, from the start"),
    "db": ("db(x)", "20·log10 of the size"),
    "ph": ("ph(x)", "Phase in degrees (AC analysis)"),
    "re": ("re(x)", "Real part (AC analysis)"),
    "im": ("im(x)", "Imaginary part (AC analysis)"),
}
SAME = {"log": "ln", "ddt": "d", "integral": "int", "mag": "abs", "phase": "ph", "pow": "pow"}


def constant(number: str, suffix: str) -> float:
    """As in a netlist: 10m, 1Meg, 5V. Letters after the factor are a unit."""
    text, value = suffix.lower(), float(number)
    if text.startswith("meg"):
        return value * 1e6
    return value * FACTORS.get(text[:1], 1.0) if text else value


def _tokens(text: str) -> list[tuple[str, object]]:
    found, at = [], 0
    text = text.rstrip()
    while at < len(text):
        match = TOKEN.match(text, at)
        if not match:
            raise FormulaError(f'"{text[at:].strip()[:12]}" does not belong into a formula.')
        kind = match.lastgroup
        if match["number"] is not None:
            found.append(("number", constant(match["number"], match["suffix"])))
        else:
            found.append((kind, match[kind]))
        at = match.end()
    return found


class _Parser:
    """Calculates while it reads. The signals come from ``signal(name)``."""

    def __init__(self, text: str, grid: np.ndarray, ac: bool,
                 signal: Callable[[str], _Value | None]) -> None:
        if len(text) > MAX_LENGTH:
            raise FormulaError("The formula is too long.")
        self.t, self.ac, self.signal = grid, ac, signal
        self.items, self.at, self.depth = _tokens(text), 0, 0

    def run(self) -> _Value:
        if not self.items:
            raise FormulaError("The formula is empty.")
        value = self.compare()
        if self.at < len(self.items):
            raise FormulaError(f'"{self.items[self.at][1]}" is not expected here.')
        return value

    def peek(self) -> object:
        kind, value = self.items[self.at] if self.at < len(self.items) else ("", None)
        return value if kind == "op" else None

    def take(self, *ops: str) -> str | None:
        found = self.peek()
        if found in ops:
            self.at += 1
            return found
        return None

    def expect(self, op: str) -> None:
        if not self.take(op):
            raise FormulaError(f'There is a "{op}" missing.')

    def compare(self) -> _Value:
        self.depth += 1
        if self.depth > MAX_DEPTH:
            raise FormulaError("The formula has too many brackets.")
        left = self.sum()
        if op := self.take("<", ">", "<=", ">="):
            a, b = np.real(left.y), np.real(self.sum().y)
            left = _Value({"<": a < b, ">": a > b, "<=": a <= b, ">=": a >= b}[op] * 1.0)
        self.depth -= 1
        return left

    def sum(self) -> _Value:
        left = self.product()
        while op := self.take("+", "-"):
            right = self.product()
            y = left.y + right.y if op == "+" else left.y - right.y
            left = _same(left, right, y)
        return left

    def product(self) -> _Value:
        left = self.sign()
        while op := self.take("*", "/"):
            right = self.sign()
            sign = 1 if op == "*" else -1
            y = left.y * right.y if op == "*" else np.divide(left.y, right.y)
            left = _Value(y, _combined(left.units, right.units, sign))
        return left

    def sign(self) -> _Value:
        if op := self.take("+", "-"):
            value = self.sign()
            return _Value(-value.y, value.units, value.label) if op == "-" else value
        return self.power()

    def power(self) -> _Value:
        base = self.atom()
        if self.take("^", "**"):
            self.depth += 1
            if self.depth > MAX_DEPTH:
                raise FormulaError("The formula has too many powers.")
            value = _power(base, self.sign())
            self.depth -= 1
            return value
        return base

    def atom(self) -> _Value:
        if self.at >= len(self.items):
            raise FormulaError("The formula ends too early.")
        kind, value = self.items[self.at]
        self.at += 1
        if kind == "number":
            return _Value(value)
        if kind == "quoted":
            return self.known(value[1:-1])
        if kind == "op":
            if value != "(":
                raise FormulaError(f'"{value}" is not expected here.')
            inside = self.compare()
            self.expect(")")
            return inside
        if self.peek() == "(":
            return self.call(value)
        found = self.signal(value)
        if found is not None:
            return found
        if value.lower() in ("time", "t") and not self.ac:
            return _Value(self.t, (0, 0, 1))
        if value.lower() in ("freq", "frequency", "f") and self.ac:
            return _Value(self.t, (0, 0, -1))
        if value.lower() == "pi":
            return _Value(np.pi)
        return self.known(value)                # the error

    def known(self, name: str) -> _Value:
        found = self.signal(name)
        if found is None:
            raise FormulaError(f"There is no signal {name}.")
        return found

    def call(self, name: str) -> _Value:
        """A function, or a signal such as V(out) and V(a,b)."""
        function = SAME.get(name.lower(), name.lower())
        if function not in FUNCTIONS and function != "pow" or name in ("I", "P", "V"):
            return self.probe(name)
        self.expect("(")
        args = [self.compare()]
        while self.take(","):
            args.append(self.compare())
        self.expect(")")
        return self.calculate(function, args)

    def probe(self, name: str) -> _Value:
        """The text between the brackets is the name of a net or part, not a formula."""
        self.expect("(")
        words = [""]
        while self.at < len(self.items) and not self.take(")"):
            _, value = self.items[self.at]
            self.at += 1
            if value == ",":
                words.append("")
            else:
                words[-1] += f"{value:g}" if isinstance(value, float) else str(value)
        if name.lower() == "v" and len(words) == 2:
            one, two = (_Value(0.0, UNITS["voltage"]) if word == "0" else self.known(f"V({word})")
                        for word in words)
            return _Value(one.y - two.y, UNITS["voltage"])
        if name.lower() == "v" and words == ["0"]:
            return _Value(0.0, UNITS["voltage"])
        if self.signal(f"{name}({words[0]})") is None and \
                not re.fullmatch(r"[vip][a-z]?", name, re.I):
            raise FormulaError(f"There is no function {name}.")
        return self.known(f"{name}({','.join(words)})")

    def calculate(self, name: str, args: list[_Value]) -> _Value:
        count = {"min": 2, "max": 2, "mean": 2, "pow": 2}.get(name, 1)
        if len(args) != count and not (name in ("min", "max") and len(args) > 2):
            raise FormulaError(f"{name} needs {count} value{'s' if count > 1 else ''} in the "
                               "brackets.")
        x = args[0]
        if name == "abs":
            return _Value(np.abs(x.y), x.units, x.label)
        if name == "sqrt":
            return _power(x, _Value(0.5))
        if name == "pow":
            return _power(*args)
        if name in ("exp", "ln", "log10", "sin", "cos", "tan", "atan"):
            return _Value({"ln": np.log, "atan": np.arctan}.get(name, getattr(np, name, None))(x.y))
        if name in ("min", "max"):
            for other in args[1:]:
                x = _same(x, other, (np.minimum if name == "min" else np.maximum)(
                    np.real(x.y), np.real(other.y)))
            return x
        if name == "db":
            return _Value(20 * np.log10(np.abs(x.y)), None, "dB")
        if name == "ph":
            y = np.atleast_1d(np.asarray(x.y))
            return _Value(np.degrees(np.unwrap(np.angle(y))), None, "deg")
        if name in ("re", "im"):
            return _Value(np.real(x.y) if name == "re" else np.imag(x.y), x.units)
        return self.over_time(name, args)

    def over_time(self, name: str, args: list[_Value]) -> _Value:
        x, t = args[0], self.t
        units = _combined(x.units, (0, 0, 1), {"d": -1, "int": 1}.get(name, 0))
        if self.ac:
            if name not in ("d", "int"):
                raise FormulaError(f"{name} makes no sense in an AC analysis.")
            turn = 2j * np.pi * t
            return _Value(x.y * turn if name == "d" else np.divide(x.y, turn), units)
        y = np.broadcast_to(np.asarray(x.y, float), t.shape)
        if len(t) < 2:
            raise FormulaError("There is only one point.")
        if name == "d":
            return _Value(np.gradient(y, t), units)
        squares = y * y if name == "rms" else y
        area = np.r_[0.0, np.cumsum(np.diff(t) * (squares[1:] + squares[:-1]) / 2)]
        if name == "int":
            return _Value(area, units)
        if name == "mean":
            width = float(np.real(np.asarray(args[1].y).flat[0]))
            if not width > 0:
                raise FormulaError("mean needs a time above zero, such as mean(V(out), 1m).")
            start = np.maximum(t - width, t[0])
            span = np.where(t > t[0], t - start, 1.0)
            y = np.where(t > t[0], (area - _integral_at(start, t, squares, area)) / span, y)
            return _Value(y, x.units)
        value = area[-1] / (t[-1] - t[0])
        return _Value(value ** 0.5 if name == "rms" else value, x.units)


def _integral_at(at: np.ndarray, t: np.ndarray, y: np.ndarray, area: np.ndarray) -> np.ndarray:
    """The integral up to these times, exact for straight lines between the points."""
    i = np.clip(np.searchsorted(t, at, side="right") - 1, 0, len(t) - 2)
    return area[i] + (at - t[i]) * (y[i] + np.interp(at, t, y)) / 2


def _combined(a: Units | None, b: Units | None, sign: int) -> Units | None:
    return None if a is None or b is None else tuple(p + sign * q for p, q in zip(a, b))


def _same(a: _Value, b: _Value, y) -> _Value:
    """Of a sum. A plain number takes the unit of the other one: V(out)-2.5"""
    if a.label or b.label:
        return _Value(y, None, a.label or b.label)
    if a.units == b.units or b.units == ONE and np.ndim(b.y) == 0:
        return _Value(y, a.units)
    if a.units == ONE and np.ndim(a.y) == 0:
        return _Value(y, b.units)
    return _Value(y, None)


def _power(base: _Value, exponent: _Value) -> _Value:
    if np.ndim(exponent.y) or np.iscomplexobj(exponent.y):
        units = None if base.units != ONE else ONE
        return _Value(np.power(base.y, np.real(exponent.y)), units)
    by = float(exponent.y)
    y = base.y * base.y if by == 2 else np.power(np.asarray(base.y, complex if
                                                            np.iscomplexobj(base.y) else float), by)
    return _Value(y, None if base.units is None else tuple(u * by for u in base.units))


def unit_name(units: Units | None) -> str:
    """V·V rather than V²: with a prefix, kV² would be a square of kilovolts."""
    if units is None:
        return ""
    if units in NAMES:
        return NAMES[units]
    if any(u != int(u) or abs(u) > 3 for u in units):
        return ""
    up = [n for n, u in zip("VAs", units) for _ in range(int(u))]
    down = [n for n, u in zip("VAs", units) for _ in range(-int(u))]
    return ("·".join(up) or "1") + "".join("/" + n for n in down)


def _grid(signals: list[Signal], start: float, stop: float) -> np.ndarray:
    """All times of these signals; for a logic signal also the moment before each change."""
    times = []
    for signal in signals:
        times.append(signal.t)
        if signal.kind == "logic":
            times.append(np.nextafter(signal.t, -np.inf))
    first = times[0]
    if all(t is first or np.array_equal(t, first) for t in times):
        return np.asarray(first, float)
    grid = np.unique(np.concatenate(times))
    return np.unique(np.r_[start, grid[(grid > start) & (grid < stop)], stop])


def _on_grid(signal: Signal, grid: np.ndarray) -> np.ndarray:
    if signal.kind == "logic":
        at = np.searchsorted(signal.t, grid, side="right") - 1
        return signal.y[np.maximum(at, 0)]
    if len(signal.t) == len(grid) and np.array_equal(signal.t, grid):
        return signal.y
    return np.interp(grid, signal.t, signal.y)


def evaluate(formula: Formula, result: Result) -> list[Signal]:
    """The new signal, once for every temperature. FormulaError if it cannot be calculated."""
    return [_evaluate(formula, result, run) for run in result.runs or [""]]


def _evaluate(formula: Formula, result: Result, run: str) -> Signal:
    signals = {s.base.lower(): s for s in result.signals if s.run == run}
    if not signals:
        raise FormulaError("There are no signals to calculate with.")
    # First only the names: the signals decide at which times it is calculated.
    used: list[Signal] = []

    def collect(name: str) -> _Value | None:
        signal = signals.get(name.lower())
        if signal is not None:
            used.append(signal)
        return None if signal is None else _Value(np.ones(2), _units(signal))

    with np.errstate(all="ignore"):
        try:
            _Parser(formula.text, np.array([1.0, 2.0]), result.ac, collect).run()
            anything = next((s for s in signals.values() if s.kind != "logic"),
                            next(iter(signals.values())))
            grid = _grid(used or [anything], result.tstart, result.tstop)
            value = _Parser(
                formula.text, grid, result.ac,
                lambda name: None if (s := signals.get(name.lower())) is None
                else _Value(_on_grid(s, grid), _units(s), _label(s))).run()
        except (OverflowError, ZeroDivisionError, TypeError) as error:
            raise FormulaError("This cannot be calculated.") from error
        y = np.array(np.broadcast_to(value.y, grid.shape))
    if result.ac and not value.label:
        y = y.astype(complex)
    elif np.iscomplexobj(y):
        y = y.real
    y[~np.isfinite(y)] = np.nan
    if np.isnan(y).all():
        raise FormulaError("The result is nowhere a number.")
    return Signal(f"{formula.name} {run}" if run else formula.name, "math", grid, y, formula.name,
                  run, value.label or unit_name(value.units))


def _units(signal: Signal) -> Units | None:
    if signal.kind == "math":
        return next((units for units, name in NAMES.items() if name == signal.math_unit), None)
    return UNITS.get(signal.kind, ONE)


def _label(signal: Signal) -> str:
    return signal.math_unit if signal.math_unit in ("dB", "deg") else ""


def add_all(formulas: list[Formula], result: Result) -> list[str]:
    """Adds the signals of the formulas, each may use the ones before it. Returns what went wrong."""
    result.signals = [s for s in result.signals if s.kind != "math"]
    problems = []
    for formula in formulas:
        try:
            if any(s.base.lower() == formula.name.lower() for s in result.signals):
                raise FormulaError("There is another signal with this name.")
            result.signals += evaluate(formula, result)
        except FormulaError as error:
            problems.append(f"{formula.name}: {error}")
    return problems
