"""Worst case analysis and Monte Carlo: what the tolerances of the parts do to one value.

The settings are comment lines, so LTspice can still read the drawing:

    *@tolerance resistors 1%            all of them; also capacitors, inductors, sources
    *@tolerance R1 0.1%                 one part, instead of the line above
    *@tolerance C1 -20%/+80%
    *@tolerance Q1 Bf=200..450 Vaf=20%  values of its model, a range or a tolerance
    *@worstcase V(out) max temp=-50,25,150 from=1m to=2m
    *@montecarlo V(out) max runs=200 spread=normal low=3.2 high=3.4

Up to MOST_CORNERS toleranced values, the worst case tries every combination of their limits. With
more, it changes one value after the other, and then puts together what makes the result larger,
and what makes it smaller.
"""

from __future__ import annotations

import itertools
import math
import random
import re
from collections.abc import Callable
from dataclasses import dataclass, field
from typing import TYPE_CHECKING

import numpy as np

from . import formulas
from .library import CLONE, library
from .logic import NetlistError, number, split_files, temperature_list
from .measure import compute, cut
from .sweep import short

if TYPE_CHECKING:
    from .simulate import Result

MOST_CORNERS = 5
MOST_RUNS = 1000
CASES = ("lowest", "nominal", "highest")        # the runs whose curves are kept
TOLERANCE = re.compile(r"^\*@tolerance\s+(\S+)\s+(\S.*?)\s*$", re.I)
ANALYSIS = re.compile(r"\*@(worstcase|montecarlo)\s+(\S+)\s+(\w+)\s*(.*)", re.I)
MEASURES = (("max", "Highest value"), ("min", "Lowest value"), ("end", "Value at the end"),
            ("mean", "Mean value"), ("rms", "RMS value"), ("pkpk", "Peak to peak"),
            ("freq", "Frequency"), ("duty", "Duty cycle"))
AC_MEASURES = (("max", "Highest magnitude"), ("min", "Lowest magnitude"),
               ("lower", "Lower cut-off frequency (-3 dB)"),
               ("upper", "Upper cut-off frequency (-3 dB)"))
GROUPS = {"resistors": ("R", "Real resistors"), "capacitors": ("C", "Real capacitors"),
          "inductors": ("L", "Real inductors"), "sources": ("VI", "")}
NODES = {"R": 2, "C": 2, "L": 2, "V": 2, "I": 2, "F": 3, "H": 3, "E": 4, "G": 4}
_PAIR = r"(?<![\w.]){}\s*=\s*(\{{[^{{}}]*\}}|[^\s(){{}}]+)"
_PAIRS = re.compile(r"(?<![\w.])([A-Za-z]\w*)\s*=\s*(\{[^{}]*\}|[^\s(){}]+)")
_LEVELS = {"DC": 1, "PULSE": 2, "SINE": 2, "SIN": 2, "EXP": 2}


# -- a tolerance as it is written ---------------------------------------------------------
@dataclass(frozen=True)
class Spec:
    low: float                      # -0.2 for -20 %, or the value itself
    high: float
    share: bool = True              # of the usual value

    def limits(self, usual: float) -> tuple[float, float]:
        if not self.share:
            return self.low, self.high
        return tuple(sorted((usual * (1 + self.low), usual * (1 + self.high))))

    def __str__(self) -> str:
        if not self.share:
            return f"{short(self.low, 6)}..{short(self.high, 6)}"
        if self.low == -self.high:
            return f"{self.high * 100:g}%"
        return f"{self.low * 100:+g}%/{self.high * 100:+g}%"


def parse_spec(text: str) -> Spec:
    """1%, ±1%, -20%/+80%, -5% (only lower), or 110..800. ValueError with a text for the user."""
    plain = text.strip().replace(" ", "").replace("±", "").replace("−", "-").replace(",", ".")
    try:
        if not plain:
            raise ValueError
        if ".." in plain:
            low, high = (number(w) for w in plain.split(".."))
            if low > high:
                raise ValueError("the first value must be the smaller one")
            return Spec(low, high, False)
        if "/" in plain:
            low, high = (float(w.removesuffix("%")) / 100 for w in plain.split("/"))
            low, high = sorted((low, high))
        else:
            high = float(plain.removesuffix("%")) / 100
            low = min(high, 0.0) if plain[0] in "+-" else -high
            high = max(high, 0.0)
        if not (math.isfinite(low) and math.isfinite(high)):
            raise ValueError("this is no number")
    except ValueError as exc:
        hint = f" ({exc})" if "must be" in str(exc) else ""
        raise ValueError(f"{text.strip()!r} is not a tolerance{hint}. Examples: 1%, -20%/+80%, or the "
                         "limits themselves, such as 110..800") from None
    if low < -1:
        raise ValueError("a value cannot be more than 100 % too small")
    if low > 0 or high < 0:
        raise ValueError("the usual value must lie between the limits")
    return Spec(low, high)


def parse_part(text: str) -> dict[str, Spec]:
    """What stands behind the name of a part: {"": tolerance of its value, "bf": ...}."""
    found = {}
    for word in re.sub(r"\s*=\s*", "=", text.split(";", 1)[0]).split():
        key, _, spec = word.rpartition("=")
        found[key.lower()] = parse_spec(spec)
    return found


# -- the values that can have one ---------------------------------------------------------
@dataclass
class Item:
    """A value of a part, and where it is in the netlist."""
    part: str
    key: str                        # "" for the value itself
    usual: float
    write: Callable[[list[str], float], None]
    spec: Spec = Spec(0.0, 0.0)

    @property
    def name(self) -> str:
        return f"{self.part} {self.key}".strip()

    def at(self, level: float) -> float:
        """-1: the lower limit, 0: the usual value, 1: the upper limit."""
        low, high = self.spec.limits(self.usual)
        return self.usual + (level * (high - self.usual) if level > 0 else level * (self.usual - low))


class Circuit:
    """The lines of a netlist whose values can be changed."""

    def __init__(self, netlist: str) -> None:
        self.lines = netlist.split("\n")
        self.models: dict[str, tuple[int, int]] = {}    # {name: first and last line}
        self.devices: list[int] = []
        self.specs: list[tuple[int, str, str]] = []     # line, part, text
        foreign = {line for text in [split_files(netlist)[1]] if text for line in text.split("\n")}
        depth, block, last = 0, None, None
        self.end = len(self.lines)
        for i, line in enumerate(self.lines):
            text = line.split(";", 1)[0].strip()
            if match := TOLERANCE.match(line.strip()):
                self.specs.append((i, match[1], match[2]))
            if not i or not text or text[0] == "*" or line in foreign:
                continue
            if text[0] == "+":                          # everything in one line
                if last is not None:
                    self.lines[last] = f"{self.lines[last].split(';', 1)[0]} {text[1:]}"
                    self.lines[i] = "*"
                continue
            last, words = i, text.lower().split()
            if words[0] == ".end":
                self.end = i
                break
            if words[0] == ".subckt" and len(words) > 1:
                block = (words[1], i) if not depth else block
                depth += 1
            elif words[0] == ".ends":
                depth -= 1
                if not depth and block:
                    self.models.setdefault(block[0], (block[1], i))
            elif words[0] == ".model" and not depth and len(words) > 1:
                self.models.setdefault(words[1].split("(")[0], (i, i))
            elif not depth and words[0][0] != ".":
                self.devices.append(i)
        self.usual = formulas.parameters(
            [line for line in self.lines if line.lower().startswith(".param")], number)
        self.clones: list[str] = []

    def value(self, text: str) -> float | None:
        try:
            return formulas.evaluate(text, self.usual, number)
        except ValueError:
            return None

    # -- what a part has ---------------------------------------------------------------
    def find(self, i: int) -> dict[str, Item]:
        """{"": its value, "rser": ...} of the part in a line. Those of its model can be written
        only after ``own_model``."""
        line = self.lines[i].split(";", 1)[0]
        words = line.split()
        name, letter = words[0], words[0][0].upper()
        shown = name[1:] if letter == "X" and name[1:2].isalpha() else name
        found: dict[str, Item] = {}

        def add(key: str, text: str, write: Callable) -> None:
            usual = self.value(text)
            if usual is not None and key.lower() not in found:
                found[key.lower()] = Item(shown, key, usual, write)

        if letter in "VI":
            if (levels := _levels(line)) is not None:
                usual = [self.value(line[a:b]) for a, b in levels]
                if None not in usual and any(usual):
                    size = max(usual, key=abs)
                    found[""] = Item(shown, "", size, _put_levels(i, usual, size))
        elif letter in NODES:
            match = re.match(rf"\s*(?:\S+\s+){{{NODES[letter] + 1}}}"
                             r"(\{[^{}]*\}|[^\s=(]+)(?=\s|$)", line)
            if match:
                add("", match[1], _put_word(i, NODES[letter]))
        for key, text in _PAIRS.findall(line):
            if letter not in "RCL" or key.lower() not in ("tol", "pwr", "v"):   # LTspice's notes
                add(key, text, _put_pair(i, key))
        model = self.model_of(i)
        if model is not None:
            first, end = self.models[model]
            header = self.lines[first].split(";", 1)[0]
            if first == end:                                    # .model
                for key, text in _PAIRS.findall(header):
                    add(key, text, _put_pair(-1, key))
            else:
                for key, text in _PAIRS.findall(header):        # its usual parameters
                    add(key, text, _put_pair(i, key))
                body = [k for k in range(first + 1, end) if self.lines[k].strip()[:1] not in ("", "*")]
                if len(body) == 1 and self.lines[body[0]].strip()[0] in "xX":
                    for key, text in _PAIRS.findall(self.lines[body[0]].split(";", 1)[0]):
                        add(key, text, _put_pair(-1, key))
        return found

    def model_of(self, i: int) -> str | None:
        words = [w for w in re.sub(r"\s*=\s*", "=", self.lines[i].split(";", 1)[0]).lower().split()
                 if "=" not in w and w != "params:"]
        if words[0][0] == "x":
            return words[-1] if words[-1] in self.models else None
        if words[0][0] in "dqmjz":
            return next((w for w in words[2:] if w in self.models), None)
        return None

    def own_model(self, i: int) -> int:
        """A copy of the model that only this part uses. Returns the line with its values."""
        name = self.model_of(i)
        if CLONE in name:
            first = name
        else:
            first = f"{name}{CLONE}{re.sub(r'[^a-z0-9]', '_', self.lines[i].split()[0].lower())}"
            a, b = self.models[name]
            block = [line for line in self.lines[a:b + 1] if line.strip()[:1] not in ("", "*")]
            pattern = re.compile(rf"(\.(?:model|subckt)\s+){re.escape(name)}(?![\w.-])", re.I)
            block[0] = pattern.sub(lambda m: m[1] + first, block[0], count=1)
            start = len(self.lines) + len(self.clones)
            self.clones += block
            self.models[first] = (start, start + len(block) - 1)
            words = self.lines[i].split()
            at = next(k for k in range(len(words) - 1, 0, -1) if words[k].lower() == name)
            words[at] = first
            self.lines[i] = " ".join(words)
        a, b = self.models[first]
        return a if a == b else a + 1

    # -- the ones with a tolerance -----------------------------------------------------
    def items(self) -> tuple[list[Item], list[str]]:
        """The toleranced values, and warnings."""
        groups: dict[str, Spec] = {}
        parts: dict[str, dict[str, Spec]] = {}
        names: dict[str, str] = {}
        for i, name, text in self.specs:
            try:
                given = parse_part(text)
            except ValueError as exc:
                raise NetlistError(f"Line {i + 1}: {name}: {exc}") from None
            if name.lower() in GROUPS:
                if "" in given:
                    groups[name.lower()] = given[""]
            else:
                parts.setdefault(name.lower(), {}).update(given)
                names[name.lower()] = name
        chosen: list[Item] = []
        warnings: list[str] = []
        for i in self.devices:
            found = self.find(i)
            letter = self.lines[i].strip()[0].upper()
            first = next(iter(found.values()), None)
            shown = first.part if first else self.lines[i].split()[0]
            own = parts.pop(shown.lower(), None)
            if own is None and letter == "X":
                own = parts.pop(self.lines[i].split()[0].lower(), None)
            wanted = dict(own or {})
            key = self.main(i, found)
            if "" in wanted and key:                    # the C of a real capacitor
                wanted.setdefault(key, wanted.pop(""))
            if key is not None and key not in wanted:
                note = re.search(r"\btol\s*=\s*([\d.]+)", self.lines[i], re.I) if letter == "R" else None
                group = groups.get(group_of(letter, _category(self.model_of(i))))
                if note:                                # as LTspice keeps it
                    wanted[key] = parse_spec(note[1])
                elif group is not None:
                    wanted[key] = group
            if key is None and letter in "VI" and "sources" in groups and own is None and \
                    re.search(r"\b(?:pwl|wavefile)\b", self.lines[i], re.I):
                warnings.append(f"{shown} follows a list of points (PWL), so the tolerance of the "
                                "sources does not change it.")
            for key, spec in wanted.items():
                item = found.get(key)
                if item is None:
                    warnings.append(f"{shown} has a tolerance for {key or 'its value'}, but " + (
                        f"no value {key}." if key else "no value that can have one."))
                    continue
                item.spec = spec
                low, high = spec.limits(item.usual)
                if not low <= item.usual <= high:
                    raise NetlistError(f"{item.name}: its value {short(item.usual, 6)} is not between "
                                       f"{short(low, 6)} and {short(high, 6)}.")
                if low < high:
                    if getattr(item.write, "line", None) == -1:
                        item.write = _put_pair(self.own_model(i), item.key)
                    chosen.append(item)
        warnings += [f"There is a tolerance for {names[name]}, but no such part." for name in parts]
        return chosen, warnings

    def main(self, i: int, found: dict[str, Item]) -> str | None:
        """What a tolerance without a name belongs to."""
        if "" in found:
            return ""
        category = _category(self.model_of(i))
        key = {"Real resistors": "r", "Real capacitors": "c", "Real inductors": "l"}.get(category)
        return key if key in found else None

    def text(self, items: list[Item], levels: list[float]) -> str:
        """The netlist with all values at these levels, see Item.at."""
        lines = self.lines + self.clones
        for item, level in zip(items, levels):
            if level:
                item.write(lines, item.at(level))
        body, clones = lines[:len(self.lines)], lines[len(self.lines):]
        return "\n".join([*body[:self.end], *clones, *body[self.end:]])


def group_of(letter: str, category: str) -> str:
    """The name of the group in GROUPS that a part belongs to, or ""."""
    return next((name for name, (letters, home) in GROUPS.items()
                 if letter in letters or home and home == category), "")


def _category(model: str | None) -> str:
    part = library().by_value(model) if model else None
    return part.category if part is not None else ""


def _levels(line: str) -> list[tuple[int, int]] | None:
    """Where the voltages or currents of a source are written."""
    match = re.match(r"\s*\S+\s+\S+\s+\S+\s+", line)
    rest = line[match.end():] if match else ""
    if form := re.match(r"(\w+)\s*\(([^()]*)\)", rest):
        count = _LEVELS.get(form[1].upper())
        numbers = [(m.start(), m.end()) for m in re.finditer(r"\{[^{}]*\}|[^\s,]+", form[2])]
        if not count or not numbers:
            return None
        start = match.end() + form.start(2)
    else:
        form = re.match(r"(?:DC\s+)?(?!AC\b)(\{[^{}]*\}|[^\s=(]+)(?=\s|$)", rest, re.I)
        if not form:
            return None
        count, numbers, start = 1, [form.span(1)], match.end()
    return [(start + a, start + b) for a, b in numbers[:count]]


def _put_levels(i: int, usual: list[float], size: float) -> Callable[[list[str], float], None]:
    def write(lines: list[str], value: float) -> None:
        line = lines[i]
        for (a, b), old in reversed(list(zip(_levels(line), usual))):
            line = f"{line[:a]}{old * value / size:.12g}{line[b:]}"
        lines[i] = line
    return write


def _put_word(i: int, nodes: int) -> Callable[[list[str], float], None]:
    pattern = re.compile(rf"(\s*(?:\S+\s+){{{nodes + 1}}})(\{{[^{{}}]*\}}|\S+)")

    def write(lines: list[str], value: float) -> None:
        lines[i] = pattern.sub(lambda m: f"{m[1]}{value:.12g}", lines[i], count=1)
    return write


def _put_pair(i: int, key: str) -> Callable[[list[str], float], None]:
    """i: -1 as long as the part has no model of its own."""
    pattern = re.compile(_PAIR.format(re.escape(key)), re.I)

    def write(lines: list[str], value: float) -> None:
        new = f"{key}={value:.12g}"
        if pattern.search(lines[i]):
            lines[i] = pattern.sub(new, lines[i], count=1)
        else:
            lines[i] = f"{lines[i].split(';', 1)[0].rstrip()} {new}"
    write.line = i
    return write


# -- what is wanted -----------------------------------------------------------------------
@dataclass
class Plan:
    random: bool
    signal: str
    measure: str
    temperatures: list[float] = field(default_factory=list)     # none: that of the circuit
    start: float | None = None                                  # of the time or frequency
    stop: float | None = None
    runs: int = 100
    normal: bool = False
    low: float | None = None                                    # what is still good
    high: float | None = None

    def line(self) -> str:
        words = ["*@montecarlo" if self.random else "*@worstcase", self.signal, self.measure]
        if self.random:
            words.append(f"runs={self.runs}")
            words += ["spread=normal"] if self.normal else []
        if self.temperatures:
            words.append("temp=" + ",".join(f"{t:g}" for t in self.temperatures))
        words += [f"{key}={short(value)}" for key, value in (
            ("from", self.start), ("to", self.stop), ("low", self.low), ("high", self.high))
            if value is not None]
        return " ".join(words)


def parse_plan(line: str) -> Plan | None:
    """None if the line is something else. ValueError with a text for the user."""
    match = ANALYSIS.match(line.strip())
    if not match:
        if re.match(r"\*@(worstcase|montecarlo)\b", line.strip(), re.I):
            raise ValueError("a signal and what counts of it are needed, such as "
                             "*@worstcase V(out) max")
        return None
    found = Plan(match[1].lower() == "montecarlo", match[2], match[3].lower())
    if found.measure not in {key for key, _ in (*MEASURES, *AC_MEASURES)}:
        raise ValueError(f"{match[3]!r} is not known. Possible are: "
                         + ", ".join(dict.fromkeys(key for key, _ in (*MEASURES, *AC_MEASURES))))
    for word in match[4].split(";", 1)[0].split():
        key, _, text = word.lower().partition("=")
        try:
            if key == "temp":
                found.temperatures = temperature_list(text.replace(",", " "))
            elif key == "runs":
                found.runs = int(text)
            elif key == "spread" and text in ("normal", "uniform"):
                found.normal = text == "normal"
            elif key in ("from", "to", "low", "high"):
                setattr(found, {"from": "start", "to": "stop"}.get(key, key), number(text))
            else:
                raise ValueError
        except ValueError:
            raise ValueError(f"{word!r} is not understood") from None
    if not 2 <= found.runs <= MOST_RUNS:
        raise ValueError(f"the number of runs must be between 2 and {MOST_RUNS}")
    for low, high in ((found.start, found.stop), (found.low, found.high)):
        if low is not None and high is not None and low >= high:
            raise ValueError("the first limit must be the smaller one")
    return found


def plan(netlist: str) -> Plan | None:
    found = None
    for i, line in enumerate(netlist.split("\n")):
        if line.lstrip()[:2] != "*@":
            continue
        try:
            new = parse_plan(line)
        except (ValueError, NetlistError) as exc:
            raise NetlistError(f"Line {i + 1}: {exc}\n    {line.strip()}") from None
        if new is not None and found is not None:
            raise NetlistError(f"Line {i + 1}: only one worst case or Monte Carlo analysis is possible "
                               "at a time.")
        found = found or new
    return found


def measured(result: Result, wanted: Plan) -> float:
    """The value that counts, nan if there is none. NetlistError if there is no such signal."""
    signal = next((s for s in result.signals if s.name.lower() == wanted.signal.lower()), None)
    if signal is None:
        raise NetlistError(f"There is no signal {wanted.signal} in the simulation. Choose another one "
                           "for the worst case. Math signals are not possible.")
    known = {key for key, _ in (AC_MEASURES if result.ac else MEASURES)}
    if wanted.measure not in known:
        raise NetlistError(f"'{wanted.measure}' is not possible in "
                           + ("an AC analysis." if result.ac else "a simulation over time."))
    t, y = signal.t, np.abs(signal.y) if result.ac else signal.y
    held = signal.kind == "logic"
    if wanted.start is not None or wanted.stop is not None:
        t, y = cut(t, y, result.tstart if wanted.start is None else wanted.start,
                   result.tstop if wanted.stop is None else wanted.stop, held)
    if len(t) < 2:
        raise NetlistError("There is no simulated time between the limits of the worst case.")
    if wanted.measure == "end":
        return float(y[-1])
    if wanted.measure in ("lower", "upper"):
        return cutoff(t, y, wanted.measure == "upper")
    return compute(t, y, held)[wanted.measure]


def cutoff(f: np.ndarray, size: np.ndarray, upper: bool) -> float:
    """Where the magnitude has fallen by 3 dB, above or below its peak. nan: nowhere."""
    if upper:
        peak = int(np.argmax(size))
        f, size = f[peak:], size[peak:]
    else:
        peak = len(size) - 1 - int(np.argmax(size[::-1]))
        f, size = f[peak::-1], size[peak::-1]
    level = size[0] / math.sqrt(2)
    below = np.flatnonzero(size < level)
    if not len(below):
        return math.nan
    k = int(below[0])
    share = (size[k - 1] - level) / (size[k - 1] - size[k])
    if f[k] > 0 and f[k - 1] > 0:
        return float(f[k - 1] * (f[k] / f[k - 1]) ** share)
    return float(f[k - 1] + share * (f[k] - f[k - 1]))


# -- the analysis -------------------------------------------------------------------------
@dataclass
class Row:
    """What one value does."""
    name: str
    usual: float
    low: float
    high: float
    spec: str
    effect: float = math.nan        # the result with it at its upper limit minus at its lower one
    at_lowest: float = math.nan     # its value where the result is lowest
    at_highest: float = math.nan


@dataclass
class Report:
    plan: Plan
    unit: str = ""
    nominal: float = math.nan
    lowest: float = math.nan
    highest: float = math.nan
    rows: list[Row] = field(default_factory=list)       # the largest effect first
    temperatures: tuple[float, float, float] = (27.0, 27.0, 27.0)       # of the CASES
    values: np.ndarray = field(default_factory=lambda: np.empty(0))     # of every random run
    runs: int = 0
    failed: int = 0
    every: bool = False             # all combinations were tried

    @property
    def good(self) -> float:
        """The share of the random runs within the limits, nan without limits."""
        low, high = self.plan.low, self.plan.high
        if low is None and high is None or not self.runs - self.failed:
            return math.nan
        inside = (self.values >= (-math.inf if low is None else low)) & \
                 (self.values <= (math.inf if high is None else high))
        return float(inside.mean())


Simulate = Callable[[str, float, Callable[[float], None]], "Result"]


def analyse(netlist: str, wanted: Plan, usual_temperature: float, simulate: Simulate,
            progress: Callable[[float], None], failures: tuple[type[Exception], ...]) \
        -> tuple[Report, dict[str, "Result"], list[str]]:
    """The report, the results of the CASES, and warnings."""
    circuit = Circuit(netlist)
    items, warnings = circuit.items()
    temperatures = wanted.temperatures or [usual_temperature]
    if not items and len(temperatures) < 2 and not (wanted.random and has_random(netlist)):
        raise NetlistError("No part has a tolerance. Set them in Simulation, Worst Case, or in the "
                           "properties of a part.")
    every = not wanted.random and len(items) <= MOST_CORNERS
    count = 1 + (wanted.runs if wanted.random else len(temperatures) * (
        2 ** len(items) if every else 2 * len(items) + 3))
    if count > MOST_RUNS + 1:
        raise NetlistError(f"The worst case needs {count} simulations. {MOST_RUNS} are possible. Give "
                           "fewer parts a tolerance, or take fewer temperatures.")
    report = Report(wanted, runs=count, every=every)
    chance = random.Random(1)               # the same ones in every run of the program
    done, reasons = 0, []
    kept: dict[str, Result] = {}
    where: dict[str, tuple[list[float], float]] = {}

    def run(levels: list[float], temperature: float, first: bool = False) -> float:
        nonlocal done
        before = done
        done += 1
        text = settled(circuit.text(items, levels), chance if wanted.random and not first else None)
        try:
            result = simulate(text, temperature,
                              lambda share: progress(min(1.0, (before + share) / count)))
        except failures as exc:
            if first:
                raise
            reasons.append(str(exc))
            return math.nan
        value = measured(result, wanted)
        if first:
            report.unit = "Hz" if wanted.measure in ("freq", "lower", "upper") else \
                "" if wanted.measure == "duty" else result[wanted.signal].unit
        if not math.isfinite(value):
            if first:
                raise NetlistError(f"{wanted.signal} has no such value with the usual parts: "
                                   f"{dict((*AC_MEASURES, *MEASURES))[wanted.measure].lower()}.")
            reasons.append("the signal has no such value")
            return math.nan
        for case, better in (("nominal", first),
                             ("lowest", first or value < report.lowest),
                             ("highest", first or value > report.highest)):
            if better:
                setattr(report, case, value)
                kept[case], where[case] = result, (list(levels), temperature)
        return value

    zero = [0.0] * len(items)
    run(zero, min(temperatures, key=lambda t: abs(t - usual_temperature)), first=True)
    if wanted.random:
        effects = _random_runs(wanted, report, items, temperatures, chance, run)
    elif every:
        effects = _corners(items, temperatures, run)
    else:
        effects = _one_by_one(items, temperatures, run, warnings)
    progress(1.0)
    report.failed = len(reasons)
    if reasons:
        few = f"{len(reasons)} of {count} simulations gave no result"
        warnings.append(f"{few}, the limits are without them. "
                        f"The first one: {_short_reason(reasons[0])}")
    report.temperatures = tuple(where[case][1] for case in CASES)
    for item, effect in zip(items, effects):
        low, high = item.spec.limits(item.usual)
        at = {case: item.at(where[case][0][items.index(item)]) for case in CASES}
        report.rows.append(Row(item.name, item.usual, low, high, str(item.spec), effect,
                               at["lowest"], at["highest"]))
    if len(temperatures) > 1:
        report.rows.append(Row("Temperature", usual_temperature, min(temperatures),
                               max(temperatures), "", effects[-1], report.temperatures[0],
                               report.temperatures[2]))
    report.rows.sort(key=lambda row: -abs(row.effect) if math.isfinite(row.effect) else 0.0)
    return report, {case: kept[case] for case in CASES}, warnings


Runner = Callable[[list[float], float], float]


def _mean(values: list[float]) -> float:
    known = [v for v in values if math.isfinite(v)]
    return sum(known) / len(known) if known else math.nan


def _corners(items: list[Item], temperatures: list[float], run: Runner) -> list[float]:
    """Every combination. Returns the effect of each value, and that of the temperature."""
    found = [(levels, t, run(list(levels), t)) for t in temperatures
             for levels in itertools.product((-1.0, 1.0), repeat=len(items))]
    effects = [_mean([v for levels, _, v in found if levels[k] > 0])
               - _mean([v for levels, _, v in found if levels[k] < 0]) for k in range(len(items))]
    return [*effects, _over_temperature([(t, v) for _, t, v in found])]


def _over_temperature(found: list[tuple[float, float]]) -> float:
    means = [_mean([v for t, v in found if t == at]) for at in sorted({t for t, _ in found})]
    known = [m for m in means if math.isfinite(m)]
    if len(known) < 2:
        return math.nan
    size = max(known) - min(known)
    return size if known.index(max(known)) >= known.index(min(known)) else -size


def _one_by_one(items: list[Item], temperatures: list[float], run: Runner,
                warnings: list[str]) -> list[float]:
    usual, changes, both = [], [[] for _ in items], {}
    for t in temperatures:
        base = run([0.0] * len(items), t)
        usual.append((t, base))
        up, down = [0.0] * len(items), [0.0] * len(items)
        for k, item in enumerate(items):
            one = [0.0] * len(items)
            values = {0.0: base}
            for level in (-1.0, 1.0):
                one[k] = level
                values[level] = run(list(one), t)
            values = {level: v for level, v in values.items() if math.isfinite(v)}
            if len(values) == 3:
                changes[k].append(values[1.0] - values[-1.0])
                span = max(values.values()) - min(values.values())
                if span > 1e-9 * abs(base) and min(
                        abs(values[0.0] - values[-1.0]), abs(values[1.0] - values[0.0])) > 0.1 * span \
                        and (values[1.0] - base) * (values[-1.0] - base) > 0:
                    both[item.name] = True
            if values:
                up[k], down[k] = max(values, key=values.get), min(values, key=values.get)
        run(up, t)
        run(down, t)
    if both:
        names = ", ".join(both)
        warnings.append(f"The result moves the same way at both limits of {names}, so its extreme can "
                        "lie in between. Check it with Monte Carlo.")
    return [*(_mean(found) for found in changes), _over_temperature(usual)]


def _random_runs(wanted: Plan, report: Report, items: list[Item], temperatures: list[float],
                 chance: random.Random, run: Runner) -> list[float]:
    """The effects are those of a straight line through all results."""
    rows, values = [], []
    low, high = min(temperatures), max(temperatures)
    for _ in range(wanted.runs):
        levels = [max(-1.0, min(1.0, chance.gauss(0, 1 / 3))) if wanted.normal else
                  chance.uniform(-1, 1) for _ in items]
        t = round(chance.uniform(low, high), 2)
        value = run(levels, t)
        if math.isfinite(value):
            values.append(value)
            rows.append([1.0, *levels, (2 * t - low - high) / (high - low) if high > low else 0.0])
    report.values = np.array(values)
    if len(values) < 2 * (len(items) + 2):
        return [math.nan] * (len(items) + 1)
    slopes = np.linalg.lstsq(np.array(rows), report.values, rcond=None)[0]
    return [float(2 * s) for s in slopes[1:]]


def _short_reason(text: str) -> str:
    lines = [line.strip() for line in text.split("\n") if line.strip()]
    return next((line for line in lines if "too small" in line or "rror" in line),
                lines[0] if lines else "")


# -- LTspice's random functions -----------------------------------------------------------
_RANDOM = re.compile(r"(?<![\w.])(mc|flat|gauss)\s*\(", re.I)


def has_random(netlist: str) -> bool:
    return any(_RANDOM.search(line) for line in _own_lines(netlist))


def _own_lines(netlist: str) -> list[str]:
    return [line for line in split_files(netlist)[0].split("\n")[1:]
            if line.strip()[:1] not in ("", "*")]


def settled(netlist: str, chance: random.Random | None) -> str:
    """mc(value, tolerance), flat(x) and gauss(x) with a number for this run. None: their middle."""
    if not has_random(netlist):
        return netlist
    foreign = {line for text in [split_files(netlist)[1]] if text for line in text.split("\n")}
    lines = netlist.split("\n")
    for i, line in enumerate(lines):
        if i and line.strip()[:1] not in ("", "*") and line not in foreign:
            lines[i] = _settled_line(line, chance)
    return "\n".join(lines)


def _settled_line(line: str, chance: random.Random | None) -> str:
    while match := _RANDOM.search(line):
        depth, commas, end = 1, [], None
        for k in range(match.end(), len(line)):
            depth += (line[k] == "(") - (line[k] == ")")
            if line[k] == "," and depth == 1:
                commas.append(k)
            if not depth:
                end = k
                break
        name = match[1].lower()
        if end is None or len(commas) != (name == "mc"):
            raise NetlistError(f"{name}() is written as " + (
                "mc(value, tolerance), such as {mc(10k, 0.01)}" if name == "mc" else f"{name}(x)")
                + f"\n    {line.strip()}")
        shift = 0.0 if chance is None else chance.gauss(0, 1) if name == "gauss" else \
            chance.uniform(-1, 1)
        if name == "mc":
            value, share = line[match.end():commas[0]], line[commas[0] + 1:end]
            new = f"(({value})*(1+({share})*({shift:.9f})))"
        else:
            new = f"(({line[match.end():end]})*({shift:.9f}))"
        line = line[:match.start()] + new + line[end + 1:]
    return line
