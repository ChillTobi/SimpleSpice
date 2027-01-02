"""Translates LTspice netlists for ngspice, above all LTspice's logic parts.

LTspice writes logic parts as special function ("A") devices::

    Axxx in1 in2 in3 in4 in5 /Q Q com TYPE [Vhigh=5 Ref=2.5 Td=10n ...]

ngspice simulates logic with XSPICE parts, which work on separate logic nets.
This module replaces the A devices by XSPICE parts and adds the bridges:

- A net that connects only logic parts with matching levels becomes a pure logic
  net.
- Every other net stays analog. A logic input reads it through a threshold
  bridge, a logic output drives it through a level bridge and Rout.

The terminal order is that of LTspice's symbol files (SpiceOrder in
lib/sym/Digital/*.asy). Everything not understood is an error: a silently
ignored parameter would give wrong results.
"""

from __future__ import annotations

import itertools
import re
from collections import defaultdict
from collections.abc import Collection
from dataclasses import dataclass, field
from pathlib import Path

import numpy as np

from . import formulas, sourcefiles
from .heat import USUAL, Power
from .ngspice import PSPICE, Watch

# Names of everything added here start with this; the user never sees them.
PREFIX = "ssx_"

MIN_DELAY = 1e-12           # XSPICE needs delays above zero
MIN_EDGE = 1e-9             # edge time of an output with Trise = 0

GATES = {"AND", "OR", "XOR", "BUF"}
SUPPORTED = GATES | {"SCHMITT", "SRFLOP", "DFLOP"}
UNSUPPORTED = {"COUNTER", "PHASEDET", "PHIDET", "MODULATE", "MODULATOR", "SAMPLEHOLD", "VARISTOR",
               "OTA", "OTA2", "MOTA", "MOTA2", "MOTA3", "MOTA8", "INV", "SCHMTBUF", "SCHMTINV"}
LEVEL_PARAMS = {"vhigh", "vlow", "td", "trise", "tfall", "rout", "cout"}
PARAMS = {
    **{t: LEVEL_PARAMS | {"ref"} for t in GATES},
    "SCHMITT": LEVEL_PARAMS | {"vt", "vh"},
    "SRFLOP": LEVEL_PARAMS | {"ref", "ic"},
    "DFLOP": LEVEL_PARAMS | {"ref", "ic"},
}

_SUFFIX = {"t": 1e12, "g": 1e9, "meg": 1e6, "k": 1e3, "mil": 25.4e-6, "m": 1e-3, "u": 1e-6,
           "n": 1e-9, "p": 1e-12, "f": 1e-15}
_NUMBER = re.compile(r"^([+-]?(?:\d+\.?\d*|\.\d+)(?:e[+-]?\d+)?)(meg|mil|[tgkmunpf])?[a-z]*$", re.I)


class NetlistError(ValueError):
    """The netlist has something SimpleSpice cannot simulate."""


def number(text: str) -> float:
    """'4.7k' -> 4700.0, by SPICE's rules (M is milli, MEG is mega)."""
    match = _NUMBER.match(text.strip())
    if not match:
        raise ValueError(f"{text!r} is not a number")
    return float(match[1]) * _SUFFIX.get((match[2] or "").lower(), 1.0)


@dataclass
class Translated:
    netlist: str
    watches: list[Watch]
    names: dict[str, str]           # net and part names as written, by lower case name
    tran: str                       # the .tran line in the netlist, "" without one
    tstop: float | None             # its end time
    ac: str = ""                    # the .ac line, "" without one
    hidden: set[str] = field(default_factory=set)   # parts whose inner nets are not shown
    temperatures: list[float] = field(default_factory=lambda: [USUAL])      # °C, one run for each
    powers: list[Power] = field(default_factory=list)
    own_models: set[str] = field(default_factory=set)       # see heat.own_models

    def at(self, temperature: float, warmer: dict[str, float] | None = None) -> str:
        """The netlist at a temperature, with parts that are warmer than that by some K."""
        lines, depth, models = self.netlist.split("\n"), 0, None
        for i, line in enumerate(lines) if warmer else ():
            first = line.split(" ", 1)[0].lower()
            depth += (first == ".subckt") - (first == ".ends")
            if depth or not first:              # inside of a part, names are used again
                continue
            if rise := warmer.get(first, warmer.get(first[1:]) if first[0] == "x" else None):
                if first[0] in "dqmj" or first[0] in "rcl" and re.search(r"\btc\d?\s*=", line, re.I):
                    lines[i] = f"{line} dtemp={rise:.6g}"
                    continue
                if first[0] != "x":
                    continue
                if models is None:
                    models = {m.lower() for m in re.findall(
                        r"^\.subckt\s+(\S+)[^\n]*\bdT=", self.netlist, re.I | re.M)}
                if any(word.lower() in models for word in line.split()[2:]):
                    lines[i] = f"{line} dT={rise:.6g}"
        lines.insert(-1, f".temp {temperature:.12g}")
        return "\n".join(lines)

    def follows(self, name: str) -> bool:
        """Does the model of this part have a temperature of its own?"""
        return self.at(0.0, {name.lower(): 1.0}) != self.at(0.0)

    @property
    def uic(self) -> bool:
        return self.tran.endswith(" uic")


@dataclass
class _Line:
    number: int
    text: str


@dataclass
class _Device:
    line: _Line
    name: str
    type: str
    nodes: list[str]                # the 8 terminals, lower case
    params: dict[str, float]
    inputs: dict[int, str] = field(default_factory=dict)    # used inputs by terminal
    outputs: dict[int, str] = field(default_factory=dict)   # used outputs by terminal

    @property
    def com(self) -> str:
        return self.nodes[7]

    def get(self, key: str, default: float) -> float:
        return self.params.get(key, default)

    @property
    def vhigh(self) -> float:
        return self.get("vhigh", 1.0)

    @property
    def vlow(self) -> float:
        return self.get("vlow", 0.0)

    @property
    def ref(self) -> float:
        return self.get("ref", (self.vhigh + self.vlow) / 2)

    @property
    def trise(self) -> float:
        return self.get("trise", 0.0)

    @property
    def tfall(self) -> float:
        return self.get("tfall", self.trise)


def _error(line: _Line, text: str) -> NetlistError:
    return NetlistError(f"Line {line.number}: {text}\n    {line.text}")


COPY = re.compile(rf"_{PREFIX}\d+$")       # the end of the name of a copy, see _Copies

# The lines around a model that comes from a file, see library/modelfile.py.
MODEL_FILE = re.compile(r"^\*@model file\b.*?^\*@end of the file[^\n]*\n?", re.M | re.S)


def split_files(text: str) -> tuple[str, str]:
    """The netlist, and the models of manufacturers in it, which are already for ngspice."""
    found = MODEL_FILE.findall(text)
    return (MODEL_FILE.sub("", text), "\n".join(f.strip() for f in found)) if found else (text, "")


def _included(text: str) -> str:
    """Files with logic parts in place of their .include, such as a part from the part editor
    beside a drawing. ngspice reads the others itself."""
    def content(match: re.Match) -> str:
        try:
            found = Path(match[1]).read_text(encoding="utf-8", errors="replace")
        except (OSError, ValueError):
            return match[0]                     # ngspice says what is wrong
        if not any(_has_logic(line) for line in logical_lines("\n" + found)[1]):
            return match[0]
        return found if MODEL_FILE.search(found) else f"*@model file\n{found}\n*@end of the file"
    return INCLUDE.sub(content, text)


INCLUDE = re.compile(r"^[ \t]*\.(?:lib|include|inc)[ \t]+\"?([^\"\n]+?)\"?[ \t]*$", re.I | re.M)


def _has_logic(line: _Line) -> bool:
    """A logic part as LTspice writes it, and not one of ngspice."""
    words = line.text.split()
    return line.text[0] in "aA" and "[" not in line.text and "%" not in line.text \
        and len(words) > 9 and words[9].upper() in SUPPORTED | UNSUPPORTED


def _with_logic(text: str) -> tuple[str, str, list[_Line]]:
    """The netlist, the models from files as they are, and those lines of them that need to be
    translated: subcircuits with logic parts, or with others that have some."""
    rest, files = split_files(text)
    if not files:
        return rest, files, []
    # {name: does it have logic, or what does it use}
    logic: set[str] = set()
    uses: dict[str, set[str]] = {}
    pieces: list[tuple[re.Match, list[tuple[str, list[_Line]]]]] = []

    def look(lines: list[_Line]) -> list[tuple[str, list[_Line]]]:
        blocks: list[tuple[str, list[_Line]]] = []
        depth = 0
        for line in lines:
            words = line.text.split()
            start = words[0].lower() == ".subckt" and len(words) > 1
            if depth == 0:
                blocks.append((words[1].lower() if start else "", []))
            depth += start
            name, block = blocks[-1]
            block.append(line)
            if name:
                uses.setdefault(name, set()).add(_Copies.used(line))
                if _has_logic(line):
                    logic.add(name)
            depth = max(0, depth - (words[0].lower() == ".ends"))
        return blocks

    look(logical_lines(rest)[1])
    for match in MODEL_FILE.finditer(text):
        before = text.count("\n", 0, match.start())
        lines = [_Line(line.number + before, line.text) for line in logical_lines(match[0])[1]]
        pieces.append((match, look(lines)))
    while more := {name for name, used in uses.items() if name not in logic and used & logic}:
        logic |= more
    moved: list[_Line] = []
    left = []
    for match, blocks in pieces:
        if not any(name in logic for name, _ in blocks):
            left.append(match[0].strip())
            continue
        first, *_, last = match[0].strip().split("\n")
        left += [first, *(line.text for name, block in blocks if name not in logic for line in block),
                 last]
        moved += [line for name, block in blocks if name in logic for line in block]
    return rest, "\n".join(left), moved


def logical_lines(text: str) -> tuple[str, list[_Line]]:
    """The title and the lines without comments, with continuations joined."""
    text = text.replace("µ", "u").replace("μ", "u")
    title, *rest = text.splitlines() or [""]
    lines: list[_Line] = []
    for i, raw in enumerate(rest, start=2):
        line = raw.split(";", 1)[0].strip()
        if not line or line.startswith("*"):
            continue
        if line.startswith("+"):
            if not lines:
                raise NetlistError(f"Line {i}: there is no line to continue\n    {line}")
            lines[-1].text += " " + line[1:].strip()
            continue
        if line.lower() == ".end":
            break
        lines.append(_Line(i, line))
    return title, lines


def _parse_device(line: _Line, models: set[str]) -> _Device | None:
    """An LTspice logic part, or None for ngspice's own XSPICE syntax."""
    if "[" in line.text or "%" in line.text:
        return None
    text = re.sub(r"\s*=\s*", "=", line.text)
    tokens = text.split()
    kind = tokens[9].upper() if len(tokens) > 9 else ""
    if kind in UNSUPPORTED:
        hint = {"INV": " Use BUF with the output on terminal 6.",
                "SCHMTINV": " Use SCHMITT with the output on terminal 6.",
                "SCHMTBUF": " Use SCHMITT."}.get(kind, "")
        raise _error(line, f"the logic part {kind} is not supported yet.{hint}")
    if kind not in SUPPORTED:
        if line.text.split()[-1].lower() in models:
            return None             # an XSPICE part with its own .model
        raise _error(line, f"unknown logic part {kind or line.text.split()[-1]!r}. "
                           f"Supported: {', '.join(sorted(SUPPORTED))}")
    params: dict[str, float] = {}
    for token in tokens[10:]:
        key, eq, value = token.partition("=")
        key = key.lower()
        if not eq or key not in PARAMS[kind]:
            raise _error(line, f"{token!r} is not supported for {kind}. "
                               f"Supported: {', '.join(sorted(PARAMS[kind]))}")
        try:
            params[key] = number(value)
        except ValueError:
            raise _error(line, f"{key} must be a plain number, not {value!r}") from None
    nodes = [n.lower() for n in tokens[1:9]]
    dev = _Device(line, tokens[0], kind, nodes, params)
    dev.inputs = {i + 1: n for i, n in enumerate(nodes[:5]) if n != dev.com}
    dev.outputs = {i: nodes[i - 1] for i in (6, 7) if nodes[i - 1] != dev.com}
    _check_device(dev)
    return dev


def _check_device(dev: _Device) -> None:
    allowed = {"BUF": {1}, "SCHMITT": {1, 2}, "SRFLOP": {1, 2}, "DFLOP": {1, 3, 4, 5}}.get(
        dev.type, {1, 2, 3, 4, 5})
    extra = set(dev.inputs) - allowed
    if extra:
        raise _error(dev.line, f"{dev.type} has no input on terminal {min(extra)}; connect it to "
                               f"the common terminal ({dev.com})")
    if not dev.inputs:
        raise _error(dev.line, f"{dev.type} has no input")
    if dev.type == "XOR" and len(dev.inputs) > 2:
        raise _error(dev.line, "XOR with more than two inputs is not supported yet")
    if dev.type == "DFLOP" and 3 not in dev.inputs:
        raise _error(dev.line, "DFLOP needs a clock on terminal 3")
    if dev.vhigh <= dev.vlow:
        raise _error(dev.line, "Vhigh must be above Vlow")
    for key in ("td", "trise", "tfall", "cout"):
        if dev.get(key, 0.0) < 0:
            raise _error(dev.line, f"{key} must not be negative")
    if dev.get("rout", 1.0) <= 0:
        raise _error(dev.line, "Rout must be above zero")
    if dev.type == "SCHMITT":
        if not {"vt", "vh"} <= dev.params.keys():
            raise _error(dev.line, "SCHMITT needs Vt (the middle of the two thresholds) and Vh "
                                   "(half the hysteresis)")
        if dev.params["vh"] < 0:
            raise _error(dev.line, "Vh must not be negative")


class _Scope:
    """The parts of the top level or of one subcircuit; nets are local to it."""

    def __init__(self, owner: _Translator, ports: set[str]) -> None:
        self.owner = owner
        self.analog = {"0", "gnd"} | ports
        self.lines: list[_Line | _Device] = []

    def add(self, line: _Line) -> None:
        if line.text[0] in "aA":
            dev = _parse_device(line, self.owner.models)
            if dev is not None:
                self.lines.append(dev)
                return
        self.lines.append(line)
        # Any mention outside of the logic parts makes a net analog. This can
        # take a value for a net name, which only costs an unneeded bridge.
        self.analog.update(re.split(r"[\s(),={}\[\]*/]+", line.text.lower()))

    def _logic_nets(self) -> set[str]:
        """Nets that can be simulated as pure logic."""
        drivers: dict[str, list[_Device]] = defaultdict(list)
        readers: dict[str, list[_Device]] = defaultdict(list)
        analog = set(self.analog)
        for dev in self.lines:
            if not isinstance(dev, _Device):
                continue
            analog.add(dev.com)
            for net in dev.outputs.values():
                drivers[net].append(dev)
            for net in dev.inputs.values():
                if dev.type == "SCHMITT":
                    analog.add(net)
                else:
                    readers[net].append(dev)
        nets = set()
        for net, devs in drivers.items():
            if net in analog or len(devs) != 1:
                continue
            drv = devs[0]
            # An output capacitance slows the edge down, and a level that does
            # not cross the threshold never switches the input.
            if drv.get("cout", 0.0) == 0 and all(
                    r.com == drv.com and drv.vlow < r.ref < drv.vhigh and r.ref == readers[net][0].ref
                    for r in readers[net]):
                nets.add(net)
        self.refs = {net: readers[net][0].ref for net in nets if readers[net]}
        return nets

    def translate(self) -> list[str]:
        self.logic = self._logic_nets()
        self.bridges: dict[tuple, str] = {}
        self.out: list[str] = []
        for item in self.lines:
            if isinstance(item, _Device):
                self._device(item)
            else:
                self.out.append(item.text)
        return self.out

    # -- parts --------------------------------------------------------------
    def _id(self) -> str:
        self.owner.count += 1
        return f"{PREFIX}{self.owner.count}"

    def _part(self, ports: str, model: str, **params: float) -> None:
        name = self._id()
        text = " ".join(f"{k}={v:.12g}" for k, v in params.items())
        self.out.append(f"a{name} {ports} {name}_m")
        self.out.append(f".model {name}_m {model}({text})")

    def _sense(self, net: str, com: str, levels: tuple[float, ...]) -> list[str]:
        """Logic nets that tell whether V(net, com) is at or above the levels."""
        key = (net, com, levels)
        if key not in self.bridges:
            node = self._id()
            # A copy of the voltage: gives the step control one node to watch,
            # also within subcircuits and with a common terminal other than 0.
            self.out.append(f"e{node} {node} 0 {net} {com} 1")
            self.owner.watches.append(Watch(node, levels))
            outs = []
            for i, level in enumerate(levels):
                self._part(f"[{node}] [{node}_{i}]", "adc_bridge", in_low=level, in_high=level,
                           rise_delay=MIN_DELAY, fall_delay=MIN_DELAY)
                outs.append(f"{node}_{i}")
            self.bridges[key] = outs
        return self.bridges[key]

    def _input(self, dev: _Device, terminal: int) -> str:
        net = dev.inputs.get(terminal)
        if net is None:
            return "null"
        return net if net in self.logic else self._sense(net, dev.com, (dev.ref,))[0]

    def _input_or_low(self, dev: _Device, terminal: int) -> str:
        """For XSPICE inputs that must be connected."""
        return self._input(dev, terminal) if terminal in dev.inputs else self._constant(False)

    def _constant(self, high: bool) -> str:
        node = self._id()
        self._part(node, "d_pullup" if high else "d_pulldown", load=0)
        return node

    def _output(self, dev: _Device, terminal: int) -> tuple[str, dict[str, float]]:
        """The logic net of an output and the delays of the part driving it."""
        net = dev.outputs.get(terminal)
        if net is None:
            return "null", self._delays(dev, None)
        if net in self.logic:
            return net, self._delays(dev, net)
        node = self._id()
        target = f"{node}_o"
        port = target if dev.com == "0" else f"%vd({target} {dev.com})"
        self._part(f"[{node}] [{port}]", "dac_bridge", out_low=dev.vlow, out_high=dev.vhigh,
                   out_undef=(dev.vlow + dev.vhigh) / 2, t_rise=dev.trise or MIN_EDGE,
                   t_fall=dev.tfall or MIN_EDGE)
        self.out.append(f"r{node} {target} {net} {dev.get('rout', 1.0):.12g}")
        if dev.get("cout", 0.0) > 0:
            self.out.append(f"c{node} {net} {dev.com} {dev.params['cout']:.12g}")
        return node, self._delays(dev, None)

    def _delays(self, dev: _Device, net: str | None) -> dict[str, float]:
        rise = fall = dev.get("td", 0.0)
        if net is not None and net in self.refs:
            # A pure logic net has no ramp: add the time the ramp needs to
            # reach the threshold of the inputs.
            share = (self.refs[net] - dev.vlow) / (dev.vhigh - dev.vlow)
            rise += dev.trise * share
            fall += dev.tfall * (1 - share)
        return {"rise_delay": max(rise, MIN_DELAY), "fall_delay": max(fall, MIN_DELAY)}

    def _buffer(self, dev: _Device, source: str) -> None:
        """Outputs that follow one logic net."""
        for terminal in dev.outputs:
            node, delays = self._output(dev, terminal)
            self._part(f"{source} {node}", "d_buffer" if terminal == 7 else "d_inverter", **delays)

    def _device(self, dev: _Device) -> None:
        if dev.type in GATES:
            inputs = [self._input(dev, t) for t in dev.inputs]
            if len(inputs) == 1:            # a gate with one input is a buffer
                self._buffer(dev, inputs[0])
                return
            for terminal in dev.outputs:
                node, delays = self._output(dev, terminal)
                model = {("AND", 7): "d_and", ("AND", 6): "d_nand", ("OR", 7): "d_or",
                         ("OR", 6): "d_nor", ("XOR", 7): "d_xor",
                         ("XOR", 6): "d_xnor"}[dev.type, terminal]
                self._part(f"[{' '.join(inputs)}] {node}", model, **delays)
            return
        if dev.type == "SCHMITT" and dev.params["vh"] == 0:     # nothing to remember
            middle = dev.params["vt"]
            self._buffer(dev, self._sense(dev.nodes[0], dev.nodes[1], (middle,))[0])
            return
        q, delays = self._output(dev, 7)
        nq, nq_delays = self._output(dev, 6)
        if q == nq == "null":
            return
        # One XSPICE part drives both outputs, so they share the longer delay.
        delays = {k: max(delays[k], nq_delays[k]) for k in delays}
        if dev.type == "DFLOP":
            data = self._input_or_low(dev, 1)
            clk, pre, clr = (self._input(dev, t) for t in (3, 4, 5))
            self._part(f"{data} {clk} {pre} {clr} {q} {nq}", "d_dff", clk_delay=MIN_DELAY,
                       set_delay=MIN_DELAY, reset_delay=MIN_DELAY, ic=self._ic(dev), **delays)
            return
        if dev.type == "SRFLOP":
            s, r = (self._input_or_low(dev, t) for t in (1, 2))
        else:
            middle, half = dev.params["vt"], dev.params["vh"]
            minus = dev.nodes[1]
            plus = dev.nodes[0]
            above, low = self._sense(plus, minus, (middle + half, middle - half))
            # One ends before the other begins, also if a fast edge passes both
            # levels at once. Both together would be an unknown level.
            s, r = self._id(), self._id()
            self._part(f"{above} {s}", "d_buffer", rise_delay=3 * MIN_DELAY, fall_delay=MIN_DELAY)
            self._part(f"{low} {r}", "d_inverter",
                       rise_delay=3 * MIN_DELAY, fall_delay=MIN_DELAY)
        self._part(f"{s} {r} {self._constant(True)} null null {q} {nq}", "d_srlatch",
                   sr_delay=MIN_DELAY, enable_delay=MIN_DELAY, set_delay=MIN_DELAY,
                   reset_delay=MIN_DELAY, ic=self._ic(dev), **delays)

    @staticmethod
    def _ic(dev: _Device) -> int:
        """IC is a voltage in LTspice; above the threshold is a 1."""
        return int("ic" in dev.params and dev.params["ic"] > dev.ref)


def _is_logic_formula(text: str) -> bool:
    return text[0] in "aA" and "{" in text and "[" not in text


class _Copies:
    """Puts the numbers into the subcircuits that have formulas in logic parts."""

    def __init__(self, lines: list[_Line], own: Collection[str] = ()) -> None:
        """own: subcircuits that were not written for this, with formulas that only ngspice knows."""
        self.own = own
        self.blocks: dict[str, list[_Line]] = {}
        self.top: list[_Line] = []
        depth, block = 0, self.top
        for line in lines:
            word = line.text.split()[0].lower()
            if word == ".subckt" and depth == 0 and len(line.text.split()) > 1:
                block = self.blocks.setdefault(line.text.split()[1].lower(), [])
            depth += word == ".subckt"
            block.append(line)
            depth -= word == ".ends"
            if depth <= 0:
                block, depth = self.top, 0
        self.values = formulas.parameters((line.text for line in self.top), number)
        self.templates = {name for name, block in self.blocks.items()
                          if any(_is_logic_formula(line.text) for line in block)}
        while True:         # and those that use one of them
            more = {name for name, block in self.blocks.items() if name not in self.templates
                    and any(self.used(line) in self.templates for line in block)}
            if not more:
                break
            self.templates |= more
        self.done: dict[tuple, str] = {}
        self.copies: list[_Line] = []

    @staticmethod
    def used(line: _Line) -> str:
        """The subcircuit that an X line uses."""
        if line.text[0] not in "xX":
            return ""
        words = [w for w in formulas.without_pairs(line.text).split() if w.lower() != "params:"]
        return words[-1].lower()

    def run(self) -> list[_Line]:
        top = [self._insert(line, self.values) for line in self.top]
        kept = [line for name, block in self.blocks.items() if name not in self.templates
                for line in block]
        return kept + self.copies + top

    def _insert(self, line: _Line, values: formulas.Values, all_lines: bool = False) -> _Line:
        try:
            if self.used(line) in self.templates:
                return self._use(line, values)
            if all_lines or _is_logic_formula(line.text):
                return _Line(line.number, formulas.insert(line.text, values, number))
        except NetlistError:
            raise
        except ValueError as exc:
            raise _error(line, str(exc)) from None
        return line

    def _use(self, line: _Line, values: formulas.Values) -> _Line:
        name = self.used(line)
        head, *body = self.blocks[name]
        own = dict(self.values)
        given = {k: formulas.evaluate(v, values, number) for k, v in formulas.pairs(line.text)}
        for key, text in formulas.pairs(head.text):
            own[key] = given[key] if key in given else formulas.evaluate(text, own, number)
        wrong = given.keys() - {key for key, _ in formulas.pairs(head.text)}
        if wrong:
            raise _error(line, f"{self._shown(name)} has no parameter {min(wrong)!r}")
        key = (name, *sorted(own.items()))
        if key not in self.done:
            self.done[key] = copy = f"{name}_{PREFIX}{len(self.done) + 1}"
            own = formulas.parameters((part.text for part in body), number, own)
            words = [w for w in formulas.without_pairs(head.text).split() if w.lower() != "params:"]
            block = [_Line(head.number, " ".join([words[0], copy, *words[2:]]))]
            if name in self.own:        # ngspice works out what is not for a logic part
                block += [_Line(head.number, f".param {k}={v:.12g}") for k, v in own.items()
                          if k not in self.values or v != self.values[k]]
                block += [_Line(part.number, ".param " + " ".join(f"{k}={v}" for k, v in left))
                          for part in body if part.text.lower().startswith(".param")
                          and (left := [p for p in formulas.pairs(part.text) if p[0] not in own])]
            block += [self._insert(part, own, name not in self.own) for part in body
                      if not part.text.lower().startswith(".param")]
            self.copies += block
        words = [w for w in formulas.without_pairs(line.text).split() if w.lower() != "params:"]
        return _Line(line.number, " ".join([*words[:-1], self.done[key]]))

    def _shown(self, name: str) -> str:
        return self.blocks[name][0].text.split()[1]


def _bracketed(line: _Line) -> _Line:
    """In the formula of a B source, ngspice puts the text of {a*b} in place without brackets, so
    that x/{a*b} would become x/a*b."""
    if line.text[0] not in "bB":
        return line
    return _Line(line.number, re.sub(r"\{([^{}]*)\}", r"({\1})", line.text))


def _ground_pins(text: str) -> str:
    """ngspice takes the net "gnd" for ground everywhere, also where it is the pin of a
    subcircuit. Such a pin gets another name."""
    if not re.search(r"^\s*\.subckt\b", text, re.I | re.M):
        return text
    lines = text.split("\n")
    stack = [False]
    for i, line in enumerate(lines):
        command = line.split(maxsplit=1)[0].lower() if line.strip() else ""
        if command == ".subckt":
            header = line
            for more in lines[i + 1:]:
                if not more.startswith("+"):
                    break
                header += " " + more[1:]
            pins = re.split(r"\bparams:|\S+\s*=", header, maxsplit=1, flags=re.I)[0].split()[2:]
            stack.append("gnd" in (pin.lower() for pin in pins))
        if stack[-1] and command[:1] != "*":
            lines[i] = re.sub(r"(?<![\w.])gnd(?![\w.])", "gnd_pin", line, flags=re.I)
        if command == ".ends" and len(stack) > 1:
            stack.pop()
    return "\n".join(lines)


class _Translator:
    def __init__(self) -> None:
        self.count = 0
        self.watches: list[Watch] = []
        self.models: set[str] = set()

    def run(self, text: str) -> Translated:
        text = _ground_pins(_included(sourcefiles.expand(text)))
        from_files = {m.lower() for m in re.findall(r"^\.subckt\s+(\S+)", split_files(text)[1],
                                                    re.I | re.M)}
        text, files, more = _with_logic(text)
        title, lines = logical_lines(text)
        lines = more + lines
        copies = _Copies(lines, from_files)
        names: dict[str, str] = {}      # as they are written in the circuit, then in its parts
        for line in [*copies.top, *lines]:
            for word in re.split(r"[\s(),={}\[\]*/]+", line.text):
                names.setdefault(word.lower(), word)
        lines = [_bracketed(line) for line in copies.run()]
        self.models = {line.text.lower().split()[1] for line in lines
                       if re.match(r"\.model\s+\S", line.text, re.I)}
        top = _Scope(self, set())
        stack = [top]
        out: list[str] = []
        analysis: _Line | None = None
        couplings: dict[frozenset[str], float] = {}
        hidden: set[str] = set()        # parts whose inner nets are nobody's business
        ac = any(line.text.split()[0].lower() == ".ac" for line in lines)
        lines, temperatures = _temperatures(lines)
        powers: list[Power] = []
        measured = not ac and _count(lines) <= MOST_CURRENTS
        shafts = _with_shaft(lines)
        for line in lines:
            command = line.text.split()[0].lower()
            if command == ".subckt":
                words = re.split(r"\s+", line.text.lower())
                ports = {w for w in words[2:] if "=" not in w}
                stack.append(_Scope(self, ports))
                stack[-1].header = line.text
            elif command == ".ends":
                if len(stack) == 1:
                    raise _error(line, ".ends without .subckt")
                scope = stack.pop()
                block = [scope.header, *scope.translate(), ".ends"]
                if len(stack) == 1:
                    out += block
                else:
                    stack[-1].lines += [_Line(line.number, t) for t in block]
            elif command == ".control":
                raise _error(line, ".control blocks are not supported")
            elif command == ".backanno":
                continue
            elif command == ".save":
                # the bridges need their own nodes saved too
                rest = " ".join(w for w in line.text.split()[1:] if w.lower() != "all")
                stack[-1].add(_Line(line.number, f".save all {rest}"))
            elif command in (".tran", ".ac"):
                if analysis is not None:
                    raise _error(line, "there is more than one .tran or .ac. Only one "
                                       "simulation can run at a time")
                analysis = line
            else:
                if line.text[0] in "kK":
                    for part in _pairs(line, couplings if len(stack) == 1 else {}):
                        stack[-1].add(part)
                    continue
                parts = _parasitics(_pulse(line), len(stack) == 1)
                # ngspice's own current of a MOSFET or JFET has the wrong sign for P-channel, and
                # leaves the body diode out
                if len(stack) == 1 and len(parts) == 1 and (
                        ac or line.text[0] in "mMjJ" or IN_SUBCKT.match(line.text)):
                    parts = _measured(parts[0])
                    if IN_SUBCKT.match(line.text):          # XQ1 is Q1 in the drawing
                        name = line.text.split()[0]
                        names[name[1:].lower()] = name[1:]
                        hidden.add(name.lower())
                if len(stack) == 1 and line.text[0] in "xX" and any(
                        COPY.sub("", w.lower()) in from_files for w in line.text.split()[2:]):
                    hidden.add(line.text.split()[0].lower())
                if len(stack) == 1 and measured:
                    parts, power = _power(line, parts, shafts)
                    powers += power
                for part in parts:
                    stack[-1].add(part)
        if len(stack) > 1:
            raise NetlistError(f".ends is missing for: {stack[-1].header}")
        _check_couplings(couplings)
        out += top.translate()
        if not ac:
            out += _save_currents(lines)
        if not any(re.match(r"\.opt\w*\b.*\bchgtol\b", line.text, re.I) for line in lines):
            out.append(CHARGE)
        if not ac and not any(re.match(r"\.opt\w*\b.*\babstol\b", line.text, re.I) for line in lines):
            out.append(MAINS if MAINS_SWITCH.search(text) else CURRENT)
        if PSPICE in files and not re.search(r"^\.opt\w*\b.*\brshunt\b", text, re.I | re.M):
            out.append(SHUNT)
        text, tstop, sweep = "", None, ""
        if ac:
            sweep = _ac(analysis)
        elif analysis is not None:
            text, tstop = _tran(analysis)
        return Translated("\n".join([title or "netlist", *out, *filter(None, (files, text, sweep)),
                                     ".end"]), self.watches, names, text, tstop, sweep, hidden,
                          temperatures, powers)


# ngspice's default of 1e-14 C makes it give up at a sharp edge on a coil that carries no
# current yet. This is 1 mV on 1 pF.
CHARGE = ".options chgtol=1e-12"
# ngspice's default of 1 pA cannot be reached in the short steps after a logic edge, when the
# capacitances of power MOSFETs are at a stiff supply: rounding alone is more than that.
CURRENT = ".options abstol=1n"
# With hundreds of volts on a few picofarads, rounding is more than that too. These are the switch in
# the converters for the mains, an input of the power modules for motors, and the drivers of power
# MOSFETs, of which the one at the top of a half bridge moves with its output.
MAINS = ".options abstol=100n"
MAINS_SWITCH = re.compile(
    r"^\.subckt\s+(?:ssp_(?:hvsw|in3|gate|half2?|hb1|high|hs|isodrv)|ir2104|ir2153|ltc4441|ucc21520)\b",
    re.I | re.M)
# A resistor of 1 TOhm from every net to ground. Without it, ngspice does not find where to
# start with some op-amps of TI, or searches forever.
SHUNT = ".options rshunt=1e12"

# For a second attempt. ngspice stops at some edges by pure chance, and the same circuit runs with
# almost any other setting. These got all of the circuits through that were collected for it.
COARSE = {"abstol": "1u", "vntol": "10u", "chgtol": "1e-11"}
# A net that only hangs on transistors that are off can be anywhere, so there is no place to start.
HOLD = {"rshunt": "1e9"}


def with_options(netlist: str, options: dict[str, str]) -> str:
    """The translated circuit with these options, except for those that are set in the circuit."""
    lines = [line for line in netlist.split("\n") if line not in (CHARGE, CURRENT, MAINS, SHUNT)]
    own = " ".join(line for line in lines if re.match(r"\.opt", line, re.I))
    ours = {}
    for line in (CHARGE, CURRENT, MAINS, SHUNT):
        if line in netlist.split("\n"):
            ours.update([line.split()[1].split("=")])
    ours.update({k: v for k, v in options.items() if not re.search(rf"\b{k}\b", own, re.I)})
    return "\n".join([*lines[:-1], *(f".options {k}={v}" for k, v in ours.items()), lines[-1]])


PULSE = re.compile(r"\bPULSE\s*\(?\s*((?:(?:\{[^}]*\}|[^\s(){},]+)[\s,]+){5})"
                   r"(\{[^}]*\}|[^\s(){},]+)(?=[\s,]+(\{[^}]*\}|[^\s(){},]+))", re.I)


def _pulse(line: _Line) -> _Line:
    """A triangle or sawtooth has an on-time of 0, which ngspice takes for endless."""
    match = PULSE.search(line.text) if line.text[0] in "vViI" else None
    try:
        if not match or number(match[2]) != 0:
            return line
        width = f"{number(match[3]) * 1e-7:.12g}"
    except ValueError:          # formulas
        return line
    return _Line(line.number, line.text[:match.start(2)] + width + line.text[match.end(2):])


def _pairs(line: _Line, known: dict[frozenset[str], float]) -> list[_Line]:
    """Coupled inductors. LTspice couples any number in one line, ngspice only two."""
    name, *coils, factor = line.text.split()
    if len(coils) < 2 or any(coil[0] not in "lL" for coil in coils):
        raise _error(line, "a coupling needs at least two inductors and a factor, such as "
                           "K1 L1 L2 0.99")
    if len({coil.lower() for coil in coils}) < len(coils):
        raise _error(line, "an inductor cannot be coupled with itself")
    try:
        value = number(factor)
    except ValueError:
        value = None                # a formula
    if value is not None and not (0 < abs(value) <= 1):
        raise _error(line, "a coupling factor is above 0 and at most 1. A minus sign turns "
                           "the winding around")
    out = []
    for one, two in itertools.combinations(coils, 2):
        pair = frozenset((one.lower(), two.lower()))
        if pair in known:
            raise _error(line, f"{one} and {two} are coupled twice")
        known[pair] = value
        extra = f"_{one}_{two}" if len(coils) > 2 else ""
        out.append(_Line(line.number, f"{name}{extra} {one} {two} {factor}"))
    return out


def _check_couplings(known: dict[frozenset[str], float]) -> None:
    """Three or more windings can have factors that no real part can have together. The
    simulation would then make energy out of nothing."""
    coils = sorted(set().union(*known))
    if len(coils) < 3 or None in known.values():
        return
    matrix = np.eye(len(coils))
    for pair, value in known.items():
        i, k = (coils.index(coil) for coil in pair)
        matrix[i, k] = matrix[k, i] = value
    if np.linalg.eigvalsh(matrix)[0] < -1e-9:
        raise NetlistError("The coupling factors do not fit together: if L1 is close to L2 and "
                           "L2 is close to L3, then L1 and L3 are coupled too. Put all windings "
                           "of a core into one line, such as K1 L1 L2 L3 0.99")


# What LTspice lets R, C, L and V have besides their value, and ngspice does not know.
PARASITIC = re.compile(r"""\b(Rser|Lser|Rpar|Cpar|RLshunt)\s*=\s*(\{[^}]*\}|[^\s"]+)""", re.I)
# only information for the user
ONLY_TEXT = re.compile(r"""\b(?:mfg|pn|type|Irms|Ipk|V|tol|pwr)\s*=\s*(?:"[^"]*"|\S+)""", re.I)
TOTAL = f"v{PREFIX}i_"           # sources that measure the current of a whole part


def _parasitics(line: _Line, top: bool) -> list[_Line]:
    """The line as parts that ngspice knows: resistance, inductance and capacitance that
    belong to a part become parts of their own. Parallel ones are across everything."""
    if line.text[0].lower() not in "rclv" or "=" not in line.text:
        return [line]
    text = line.text if line.text[0] in "vV" else ONLY_TEXT.sub("", line.text)
    found = {}
    for key, value in PARASITIC.findall(text):
        try:
            if number(value) > 0:
                found[key.lower()] = value
            elif number(value) < 0:
                raise _error(line, f"{key} is below zero")
        except NetlistError:
            raise
        except ValueError:
            found[key.lower()] = value          # an expression
    words = PARASITIC.sub("", text).split()
    if len(words) < 4 or not found:
        return [_Line(line.number, " ".join(words))]
    name, first, last, *rest = words
    tag = f"{PREFIX}{name.lower()}"
    out, node = [], first
    if top and name[0] not in "vV":
        out.append(f"{TOTAL}{name.lower()} {first} {tag}_a 0")
        first = node = f"{tag}_a"
    if "rser" in found:
        out.append(f"r{tag}_s {node} {tag}_b {found['rser']}")
        node = f"{tag}_b"
    if "lser" in found:
        out.append(f"l{tag}_s {node} {tag}_c {found['lser']}")
        if "rlshunt" in found:
            out.append(f"r{tag}_l {node} {tag}_c {found['rlshunt']}")
        node = f"{tag}_c"
    out.append(" ".join([name, node, last, *rest]))
    if "rpar" in found:
        out.append(f"r{tag}_p {first} {last} {found['rpar']}")
    if "cpar" in found:
        out.append(f"c{tag}_p {first} {last} {found['cpar']}")
    return [_Line(line.number, t) for t in out]


# {first letter: (ngspice's name of the current, how it is shown)}
CURRENTS = {"r": ("i", "I"), "c": ("i", "I"), "d": ("id", "I"), "s": ("i", "I"),
            "q": ("ic", "Ic"), "m": ("id", "Id"), "j": ("id", "Id"), "i": ("c", "I")}
MOST_CURRENTS = 100             # more would make large circuits slow


# a transistor or diode whose model is a subcircuit, as the drawing writes it
IN_SUBCKT = re.compile(r"[xX][qQmMdDjJ]\S*(?:\s+[^\s=]+){3,4}\s*$")


def _measured(line: _Line) -> list[_Line]:
    """A part with a source that measures its current: ngspice itself has no currents of
    parts in an AC analysis, and none of subcircuits."""
    name, *rest = line.text.split()
    if IN_SUBCKT.match(line.text):
        tag = name[1:].lower()
        node = f"{PREFIX}{tag}_a"
        return [_Line(line.number, f"{TOTAL}{tag} {rest[0]} {node} 0"),
                _Line(line.number, " ".join([name, node, *rest[1:]]))]
    if name[0].lower() not in CURRENTS or len(rest) < 3:
        return [line]
    node = f"{PREFIX}{name.lower()}_a"
    return [_Line(line.number, f"{TOTAL}{name.lower()} {rest[0]} {node} 0"),
            _Line(line.number, " ".join([name, node, *rest[1:]]))]


def _count(lines: list[_Line]) -> int:
    """The parts whose power is measured."""
    depth = count = 0
    for line in lines:
        word = line.text.split()[0].lower()
        depth += (word == ".subckt") - (word == ".ends")
        count += depth == 0 and word[0] in "rlcdsviqmjx"
    return count


def _power(line: _Line, parts: list[_Line], shafts: Collection[str]) -> tuple[list[_Line], list[Power]]:
    """How to measure the power of a part. Parts with more than two pins, and current sources,
    get sources that measure the current into their pins."""
    letter = line.text[0].lower()
    words = formulas.without_pairs(line.text).split()
    name = words[0].lower()
    total = f"{TOTAL}{name}#branch"
    if letter in "rdsv" and len(words) > 3 - (letter == "v"):
        own = {"r": f"@{name}[i]", "d": f"@{name}[id]", "s": f"@{name}[i]", "v": f"{name}#branch"}
        return parts, [Power(words[0], [(words[1], (total, own[letter]))], words[2],
                             words[3] if letter == "d" and len(words) > 3 else "")]
    if letter in "lc" and len(words) > 2:
        found = {}
        for key, text in PARASITIC.findall(line.text):
            try:
                found[key.lower()] = number(text)
            except ValueError:
                return parts, []            # a formula
        if found.get("rser", 0) > 0 or found.get("rpar", 0) > 0:
            own = f"@{name}[i]" if letter == "c" else f"{name}#branch"
            return parts, [Power(words[0], [(words[1], (total, own))], words[2], "",
                                 found.get("rser", 0.0), found.get("rpar", 0.0))]
        return parts, []
    if letter == "i" and len(words) > 2:
        new = f"{PREFIX}{name}_a"
        head, tail = re.match(r"(\S+\s+)\S+(.*)", line.text, re.S).groups()
        return [_Line(line.number, f"{TOTAL}{name} {words[1]} {new} 0"),
                _Line(line.number, head + new + tail)], [
                    Power(words[0], [(words[1], (total,))], words[2])]
    words = [w for w in words if w.lower() != "params:"]
    model = words[-1]
    if letter not in "qmjx" or len(words) < 4 - (model.lower() in shafts):
        return parts, []
    if letter == "x" and model.lower().startswith(("74hc", "cd4", *LOSSLESS)):
        return parts, []                    # logic without supply pins, or a source
    nodes = words[1:-1]
    inside = letter == "x" and not IN_SUBCKT.match(line.text)
    # the last pin is known from the others. Ground is best, as a model may send its current there
    last = nodes.index("0") if inside and "0" in nodes else len(nodes) - 1
    if inside and model.lower() in shafts:
        last = len(nodes)                   # what a shaft gives comes from nowhere: measure all
    if letter == "q" and len(nodes) > 3:
        last = 2                            # the emitter. The fourth one is the substrate
    if not inside and letter == "x":        # XQ1 is Q1
        total = f"{TOTAL}{name[1:]}#branch"
    out, pins, renamed = list(parts[:-1]), [], parts[-1].text.split()
    for k, node in enumerate(nodes):
        if k == last or not inside and node == nodes[last]:
            continue
        if k == 0 and len(parts) > 1:       # has its source already
            pins.append((node, (total,)))
            continue
        tag = f"{PREFIX}p{k}_{name}"
        shown = letter != "x" and k == 0    # the collector or drain current
        source = f"{TOTAL}{name}" if shown else f"v{tag}"
        out.append(_Line(line.number, f"{source} {node} {tag} 0"))
        renamed[k + 1] = tag
        pins.append((node, (f"{source}#branch",)))
    out.append(_Line(line.number, " ".join(renamed)))
    name = words[0][1:] if letter == "x" and words[0][1:2].isalpha() else words[0]
    return out, [Power(name, pins, nodes[last] if last < len(nodes) else "0", model)]




def _with_shaft(lines: list[_Line]) -> set[str]:
    """The models of parts that turn. One of their pins is called shaft, only a gearbox has two."""
    words = (line.text.lower().split() for line in lines)
    return {w[1] for w in words if w[0] == ".subckt" and "shaft" in w[2:]} | {"gear"}


LOSSLESS = ("pwm", "bat_")                 # parts of the library that are ideal sources


def _temperatures(lines: list[_Line]) -> tuple[list[_Line], list[float]]:
    """The temperatures to simulate, from .temp, .step temp and .options temp=, as in LTspice."""
    kept, found = [], []
    for line in lines:
        words = line.text.split()
        command = words[0].lower()
        try:
            if command == ".temp" and len(words) > 1:
                found += [number(w.strip(",")) for w in words[1:]]
                continue
            if command == ".step" and "temp" in (w.lower() for w in words[1:3]):
                found += _steps([w for w in words[1:] if w.lower() not in ("temp", "lin")])
                continue
            if command.startswith(".opt") and (match := re.search(
                    r"\btemp\s*=\s*(\S+)", line.text, re.I)):
                found.append(number(match[1]))
                rest = line.text[:match.start()] + line.text[match.end():]
                if len(rest.split()) > 1:
                    kept.append(_Line(line.number, rest))
                continue
        except ValueError as exc:
            raise _error(line, f"the temperatures must be numbers in °C ({exc}), such as "
                               ".temp 85 or .step temp -50 150 25") from None
        if command == ".step":
            raise _error(line, "a .step cannot be inside of a part")
        kept.append(line)
    found = list(dict.fromkeys(round(t, 9) for t in found)) or [USUAL]
    if min(found) < -273 or max(found) > 1000:
        raise NetlistError("The temperatures must be between -273 and 1000 °C.")
    if len(found) > MOST_RUNS:
        raise NetlistError(f"{len(found)} temperatures are too many. {MOST_RUNS} are possible.")
    return kept, found


MOST_RUNS = 25


def temperature_line(text: str) -> str:
    """The command for temperatures as they are written in the settings: "25 85" or
    "-50 to 150 step 25". Empty for the usual one."""
    words = text.lower().replace("°c", " ").replace(";", " ").split()
    if not words:
        return ""
    if "to" in words or "step" in words:
        line = ".step temp " + " ".join(w.strip(",") for w in words if w not in ("to", "step"))
        if len(line.split()) == 4:
            line += " 10"
    else:
        line = ".temp " + " ".join(w for word in words for w in word.split(",") if w)
    try:
        _temperatures([_Line(1, line)])
    except NetlistError as exc:
        if "Line 1" in str(exc):
            raise NetlistError("The temperatures must be numbers in °C, such as 85, or -40 25 85, or "
                               "-50 to 150 step 25.") from None
        raise
    return line


def temperature_list(text: str) -> list[float]:
    """The numbers of what is written in the settings."""
    return _temperatures([_Line(1, temperature_line(text))])[1]


def temperature_text(line: str) -> str:
    """The other way round. "" if the line has no temperature."""
    words = line.split()
    if words[:1] and words[0].lower() == ".temp":
        return " ".join(words[1:])
    if len(words) > 2 and words[0].lower() == ".step" and words[1].lower() == "temp":
        if words[2].lower() == "list":
            return " ".join(words[3:])
        return "{} to {} step {}".format(*words[2:5]) if len(words) == 5 else ""
    return ""


def _steps(words: list[str]) -> list[float]:
    if words and words[0].lower() == "list":
        return [number(w) for w in words[1:]]
    first, last, step = (number(w) for w in words)
    if step == 0 or (last - first) / step < 0 or (last - first) / step > 1000:
        raise ValueError("the step does not lead from the first to the last one")
    return [first + step * i for i in range(int((last - first) / step + 1e-9) + 1)]


def _save_currents(lines: list[_Line]) -> list[str]:
    """Have the currents of the parts recorded, except of those in subcircuits."""
    depth, wanted = 0, []
    for line in lines:
        word = line.text.split()[0].lower()
        depth += (word == ".subckt") - (word == ".ends")
        if depth == 0 and word[0] in CURRENTS and word[0] != "i":
            wanted.append(f"@{word}[{CURRENTS[word[0]][0]}]")
    if not wanted or len(wanted) > MOST_CURRENTS:
        return []
    return [".save all " + " ".join(wanted)]


def _tran(line: _Line) -> tuple[str, float]:
    """LTspice's .tran for ngspice, and its end time.

    LTspice allows ``.tran Tstop`` and a Tstep of 0; ngspice needs a Tstep, which
    also limits the time step.
    """
    words = line.text.split()[1:]
    options = [w.lower() for w in words if re.match(r"^[a-z]+$", w, re.I)]
    values = [w for w in words if w.lower() not in options]
    for option in options:
        if option != "uic":
            raise _error(line, f"the .tran option {option!r} is not supported yet")
    if not values:
        raise _error(line, ".tran needs a stop time")
    if len(values) == 1:
        values = ["0", *values]
    try:
        numbers = [number(v) for v in values]
    except ValueError as exc:
        raise _error(line, f"the times of .tran must be plain numbers ({exc})") from None
    step, stop, *more = numbers
    start = more[0] if more else 0.0
    if stop <= start or min(numbers) < 0:
        raise _error(line, "the stop time of .tran must be after the start time")
    if step == 0:
        step = (stop - start) / 1000
    values = [step, stop, *more]
    texts = [f"{v:.12g}" for v in values]
    # the end as ngspice reads it: the step control has to aim at exactly that
    return ".tran " + " ".join(texts + options), float(f"{stop:.12g}")


def _ac(line: _Line) -> str:
    """.ac dec 100 10 1Meg, with plain numbers."""
    words = line.text.split()[1:]
    if len(words) != 4 or words[0].lower() not in ("dec", "oct", "lin"):
        raise _error(line, ".ac needs dec, oct or lin, the number of points, and the first and "
                           "last frequency, such as .ac dec 100 10 1Meg")
    try:
        points, first, last = (number(w) for w in words[1:])
    except ValueError as exc:
        raise _error(line, f"the values of .ac must be plain numbers ({exc})") from None
    if points < 1 or points != int(points):
        raise _error(line, "the number of points of .ac must be a whole number above zero")
    if not 0 <= first <= last or first == 0 and words[0].lower() != "lin":
        raise _error(line, "the frequencies of .ac must be above zero and rising")
    return f".ac {words[0].lower()} {int(points)} {first:.12g} {last:.12g}"


def translate(text: str) -> Translated:
    """Translate a netlist in LTspice's syntax for ngspice."""
    return _Translator().run(text)
