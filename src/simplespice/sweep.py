"""Parameter sweeps: the circuit is simulated once for each value, as with LTspice's .step.

    .step param R 1k 10k 1k             linear: from, to, step
    .step dec param C 1n 1u 3           logarithmic: values per decade, or oct for per octave
    .step param R list 1k 2.2k 4.7k
    .step V1 5 15 5                     the constant voltage or current of a source

Several of them give every combination. Temperatures (.step temp) are handled in logic.py.
"""

from __future__ import annotations

import itertools
import math
import re
from collections.abc import Callable
from dataclasses import dataclass

from . import formulas
from .logic import NetlistError, number, split_files

MOST_RUNS = 50
MOST_RANDOM = 200                   # with mc() and the like, where every run counts
OWN = "_value"                      # R1_value is what the sweep of R1 is called in the drawing
_PREFIXES = ((1e12, "T"), (1e9, "G"), (1e6, "Meg"), (1e3, "k"), (1.0, ""), (1e-3, "m"), (1e-6, "u"),
             (1e-9, "n"), (1e-12, "p"), (1e-15, "f"))
EXAMPLES = ".step param R 1k 10k 1k, or .step param R list 1k 2.2k 4.7k"


@dataclass
class Step:
    kind: str                       # "param" or "source"
    name: str
    values: list[float]

    @property
    def title(self) -> str:
        return self.name.removesuffix(OWN)

    def labels(self) -> list[str]:
        """R=1k, R=2.2k, ... with as many digits as needed to tell them apart."""
        for digits in (4, 6, 9, 12, 17):
            texts = [short(v, digits) for v in self.values]
            if len(set(texts)) == len(texts):
                break
        return [f"{self.title}={text}" for text in texts]


def short(value: float, digits: int = 12) -> str:
    """4700 -> "4.7k", as in a netlist: mega is Meg."""
    if value == 0:
        return "0"
    size = abs(float(f"{value:.{digits}g}"))
    factor, prefix = next(((f, p) for f, p in _PREFIXES if size >= f * (1 - 1e-12)), _PREFIXES[-1])
    text = f"{value / factor:.{digits}g}"
    return f"{value:.{digits}g}" if "e" in text else text + prefix


def is_step(line: str) -> bool:
    """A .step of something else than the temperature."""
    words = line.lower().split()
    return words[:1] == [".step"] and "temp" not in words[1:3]


def parse(line: str, most: int = MOST_RUNS) -> Step:
    """ValueError with a text for the user if it is wrong."""
    words = line.split(";", 1)[0].replace(",", " ").split()[1:]
    scale = words.pop(0).lower() if words and words[0].lower() in ("lin", "dec", "oct") else "lin"
    if not words:
        raise ValueError(f".step needs a parameter and its values, such as {EXAMPLES}")
    kind, name = "source", words.pop(0)
    if name.lower() == "param":
        if not words:
            raise ValueError(f"the name of the parameter is missing, such as {EXAMPLES}")
        kind, name = "param", words.pop(0)
    elif name[0] not in "vViI" or any("(" in w for w in words[:1]) or "(" in name:
        raise ValueError(f"{name} cannot be stepped. Write a parameter into the value of the part, "
                         f"such as {{R}}, and step it: {EXAMPLES}")
    if not re.fullmatch(r"\w+", name):
        raise ValueError(f"{name!r} is not a name")
    try:
        if words[:1] and words[0].lower() == "list":
            values = [number(w) for w in words[1:]]
        elif len(words) == 3:
            values = spread(*(number(w) for w in words), scale)
        else:
            raise ValueError("the first value, the last one and the step are needed")
    except ValueError as exc:
        raise ValueError(f"{exc}. Examples: {EXAMPLES}") from None
    values = list(dict.fromkeys(values))
    if not values:
        raise ValueError(f"the list has no values. Examples: {EXAMPLES}")
    if len(values) > most:
        raise ValueError(f"{len(values)} values are too many. {most} are possible")
    return Step(kind, name, values)


def spread(first: float, last: float, step: float, scale: str = "lin") -> list[float]:
    """The values of a .step. dec and oct: step is the number of values per decade or octave."""
    if scale == "lin":
        if first == last:
            return [first]
        if step == 0 or (last - first) / step < 0:
            raise ValueError("the step does not lead from the first to the last one")
        count = (last - first) / step
    else:
        if first <= 0 or last <= 0 or step <= 0:
            raise ValueError("logarithmic values and their number must be above zero")
        ratio = 10 if scale == "dec" else 2
        count = abs(math.log(last / first, ratio)) * step
    if count > 1000:
        raise ValueError(f"these are too many values. {MOST_RUNS} are possible")
    steps = range(int(count + 1e-6) + 1)
    if scale == "lin":
        return [float(f"{first + step * i:.12g}") for i in steps]
    sign = 1 if last >= first else -1
    return [float(f"{first * ratio ** (sign * i / step):.12g}") for i in steps]


def evenly(first: float, last: float, count: int, logarithmic: bool = False) -> list[float]:
    """So many values from the first to the last one. Logarithmic ones have four digits."""
    if count < 2 or first == last:
        raise ValueError("At least two different values are needed.")
    if not logarithmic:
        return [float(f"{first + (last - first) * i / (count - 1):.12g}") for i in range(count)]
    if first <= 0 or last <= 0:
        raise ValueError("Logarithmic values must be above zero.")
    inner = [float(f"{first * (last / first) ** (i / (count - 1)):.4g}") for i in range(1, count - 1)]
    return [first, *inner, last]


def evenness(values: list[float]) -> str:
    """ "lin", "log" or "list": how the values are spread."""
    if len(values) > 2:
        steps = [b - a for a, b in itertools.pairwise(values)]
        if all(math.isclose(s, steps[0], rel_tol=1e-6) for s in steps):
            return "lin"
        if min(values) > 0:
            ratios = [math.log(b / a) for a, b in itertools.pairwise(values)]
            if len(values) > 3 and all(math.isclose(r, ratios[0], abs_tol=2e-3) for r in ratios):
                return "log"
    return "list"


def step_line(name: str, values: list[float]) -> str:
    """The command for these values."""
    if len(values) > 3 and evenness(values) == "lin":
        step = (values[-1] - values[0]) / (len(values) - 1)
        line = f".step param {name} {short(values[0])} {short(values[-1])} {short(step)}"
        if len(parse(line).values) == len(values):
            return line
    return f".step param {name} list " + " ".join(short(v) for v in values)


# -- in a netlist --------------------------------------------------------------------
@dataclass
class Variants:
    """The netlists of a sweep: (label, netlist). One without a label if there is no sweep."""
    runs: list[tuple[str, str]]
    warnings: list[str]


def variants(netlist: str, chance: bool = False) -> Variants:
    """The numbers of the lines stay as they are, for the messages. chance: the values are random,
    so a parameter can be there only to count the runs."""
    most = MOST_RANDOM if chance else MOST_RUNS
    # what is in a model file or a subcircuit is nobody's business
    inside = {line for text in [split_files(netlist)[1]] if text for line in text.split("\n")}
    lines = netlist.split("\n")
    steps: list[tuple[int, Step]] = []
    top: list[int] = []
    depth = 0
    for i, line in enumerate(lines):
        word = line.split(maxsplit=1)[0].lower() if line.strip() else ""
        if word == ".end":
            break
        depth += word == ".subckt"
        if i and depth <= 0 and word and word[0] not in "*;" and line not in inside:
            top.append(i)
            if is_step(line):
                whole = line.split(";", 1)[0]
                for more in itertools.takewhile(lambda m: m.startswith("+"), lines[i + 1:]):
                    whole += " " + more[1:]
                try:
                    steps.append((i, parse(whole, most)))
                except ValueError as exc:
                    raise NetlistError(f"Line {i + 1}: {exc}\n    {line.strip()}") from None
        depth -= word == ".ends"
    if not steps:
        return Variants([("", netlist)], [])
    names = [step.name.lower() for _, step in steps]
    if len(set(names)) < len(names):
        raise NetlistError("The same thing is stepped twice: "
                           + next(s.name for _, s in steps if names.count(s.name.lower()) > 1) + ".")
    count = math.prod(len(step.values) for _, step in steps)
    if count > most:
        raise NetlistError(f"The sweep needs {count} simulations. {most} are possible.")

    warnings = []
    change: list[Callable[[list[str], float], None]] = []
    for i, _ in steps:
        for k in range(i + 1, len(lines)):              # its continuation
            if not lines[k].startswith("+"):
                break
            lines[k] = "*"
            top = [t for t in top if t != k]
        lines[i] = "*"
        top = [t for t in top if t != i]
    for i, step in steps:
        change.append(_parameter(lines, top, i, step, warnings) if step.kind == "param"
                      else _source(lines, top, step))
    runs = []
    # the first .step changes fastest, as in LTspice
    for chosen in itertools.product(*(range(len(s.values)) for _, s in reversed(steps))):
        chosen = chosen[::-1]
        text = list(lines)
        for (_, step), at, put in zip(steps, chosen, change):
            put(text, step.values[at])
        label = " ".join(step.labels()[at] for (_, step), at in zip(steps, chosen))
        runs.append((label, "\n".join(text)))
    return Variants(runs, [] if chance else warnings)


def _parameter(lines: list[str], top: list[int], place: int, step: Step,
               warnings: list[str]) -> Callable[[list[str], float], None]:
    """Takes the usual value out. The one of each run goes where the .step was."""
    pair = re.compile(rf"(?<!\w){re.escape(step.name)}\s*=\s*(\{{[^{{}}]*\}}|[^\s{{}}]+)", re.I)
    used, command = False, ""
    word = re.compile(rf"(?<![\w.]){re.escape(step.name)}(?![\w.])(?!\s*=[^=])", re.I)
    for i in top:
        if not lines[i].startswith("+"):
            command = lines[i].split()[0].lower()
        if command.startswith(".param"):
            lines[i] = pair.sub("", lines[i])
            if not formulas.pairs(lines[i]):
                # a continuation can follow
                lines[i] = "+" if lines[i].startswith("+") else ".param"
        used = used or bool(word.search(lines[i]))
    if not used:
        warnings.append(f"Nothing in the circuit uses the parameter {step.name}, so its sweep "
                        f"changes nothing. Write {{{step.name}}} into the value of a part.")
    # .param without anything behind it is no command
    for k, i in enumerate(top):
        following = top[k + 1:k + 2]
        if lines[i] == ".param" and not (following and lines[following[0]].startswith("+")):
            lines[i] = "*"

    def put(text: list[str], value: float) -> None:
        text[place] = f".param {step.name}={value:.12g}"
    return put


def _source(lines: list[str], top: list[int], step: Step) -> Callable[[list[str], float], None]:
    """The constant part of a source, before its AC value."""
    for i in top:
        words = lines[i].split()
        if words[0].lower() != step.name.lower() or len(words) < 3:
            continue
        rest = " ".join(words[3:])
        match = re.fullmatch(r"(?:(?:DC\s+)?(?!AC\b)[^\s()]+)?\s*(AC\b.*)?", rest, re.I)
        if not match or lines[i + 1:i + 2] and lines[i + 1].startswith("+"):
            raise NetlistError(f"Line {i + 1}: only a source with a constant value can be stepped. "
                               f"Write a parameter into its value, such as {{V}}, and step that\n"
                               f"    {lines[i]}")

        def put(text: list[str], value: float) -> None:
            text[i] = " ".join([*words[:3], f"{value:.12g}", match[1] or ""]).rstrip()
        return put
    raise NetlistError(f"There is no source {step.name} to step.")
