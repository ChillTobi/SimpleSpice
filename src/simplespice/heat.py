"""Power loss and temperature of the parts.

The loss of a part is what flows into all of its pins. With the thermal resistance from its
datasheet it gives the temperature of the chip, once everything has warmed up. Settings that
LTspice does not have are comments in the netlist, so it can still read the drawing::

    *@heating                 parts warm up by their own loss, which changes how they behave
    *@heatsink Q1 5           Q1 is on a heat sink, 5 K/W from the case to the air
    *@package Q1 TO-247       Q1 is in another package than usual
    *@temperature R1 85       R1 is at 85 °C, the rest at the temperature of the circuit. With
                              several, such as -50 to 150 step 25, there is one simulation for each

See heatsink.py for heat sinks with a material and dimensions.
"""

from __future__ import annotations

import re
from dataclasses import dataclass, field
from typing import TYPE_CHECKING

import numpy as np

from .heatsink import PACKAGES, HeatSink, parse
from .library import CLONE, library
from .units import si

if TYPE_CHECKING:
    from .simulate import Result, Signal

USUAL = 27.0                    # °C, SPICE's temperature without another one
HEATING = "*@heating"
SINK = re.compile(r"^\*@heatsink\s+(\S+)\s+(\S.*?)\s*$", re.I)
OWN = re.compile(r"^\*@temperature\s+(\S+)\s+(\S.*?)\s*$", re.I)
PACKAGE = re.compile(r"^\*@package\s+(\S+)\s+(\S.*?)\s*$", re.I)
RUNAWAY = 400.0                 # K above the air: nothing survives that


@dataclass
class Power:
    """How the power of a part is measured: the current into each pin but the last one."""
    name: str                       # as it is shown
    pins: list[tuple[str, tuple[str, ...]]]     # (net, names the current may have in ngspice)
    ref: str                        # the net of the last pin
    model: str = ""
    series: float = 0.0             # loss of a coil or capacitor: only in its resistances
    parallel: float = 0.0


@dataclass(frozen=True)
class Thermal:
    title: str                      # of the part
    air: float                      # K/W, from the chip to the air without a heat sink
    case: float                     # K/W, from the chip to the case
    limit: float                    # °C
    sink: HeatSink | None = None
    contact: float = 100.0          # mm² at the heat sink

    def rise(self, watts: float, air: float = USUAL) -> float:
        """How much hotter than the air the chip gets, in K."""
        if self.sink is None:
            return watts * self.air
        return watts * self.case + self.sink.rise(watts, self.contact, air)


@dataclass
class Settings:
    heating: bool = False
    sinks: dict[str, HeatSink] = field(default_factory=dict)    # by lower case name
    packages: dict[str, str] = field(default_factory=dict)      # also
    own: dict[str, str] = field(default_factory=dict)           # temperatures, as written
    warnings: list[str] = field(default_factory=list)


def settings(netlist: str) -> Settings:
    found = Settings()
    for line in netlist.splitlines():
        line = line.strip()
        if line.lower() == HEATING:
            found.heating = True
        elif match := SINK.match(line):
            try:
                found.sinks[match[1].lower()] = parse(match[2])
            except ValueError as exc:
                found.warnings.append(f"The heat sink of {match[1]} is left out: {exc}")
        elif match := OWN.match(line):
            found.own[match[1].lower()] = match[2]
        elif match := PACKAGE.match(line):
            name = next((p for p in PACKAGES if p.lower() == match[2].lower()), None)
            if name:
                found.packages[match[1].lower()] = name
            else:
                found.warnings.append(f"{match[1]}: the package '{match[2]}' is not known.")
    return found


def own_models(netlist: str) -> set[str]:
    """Names of models in the netlist that are not those of the library, in lower case."""
    known, own = library(), set()
    for line in netlist.splitlines():
        words = line.lower().split()
        if len(words) > 1 and words[0] in (".model", ".subckt") and known.by_value(words[1]):
            first = next((text for text in known.models_for([words[1]]).splitlines()
                          if text.lower().split()[:2] == words[:2]), "")
            if first.lower().split() != words:
                own.add(words[1])
    # copies with other values, see tolerance.py
    copies = {name for name in (m.lower() for m in _DEFINED.findall(netlist)) if CLONE in name}
    return {name for name in own if CLONE not in name} | {
        name for name in copies if name.split(CLONE)[0] in own}


_DEFINED = re.compile(r"^\.(?:model|subckt)\s+(\S+)", re.I | re.M)


def thermal(name: str, model: str, chosen: Settings) -> Thermal | None:
    """The thermal data of a part of the library, in its package and on its heat sink."""
    part = library().by_value(model)
    if part is not None and part.base:              # a model of the manufacturer
        part = library().parts.get(part.base, part)
    if part is None or not part.thermal:
        return None
    air, case, limit = (float(v) for v in part.thermal.split())
    own = chosen.packages.get(name.lower(), part.package)
    package = PACKAGES[own]
    if own != part.package:
        air, case = package.air, package.case
    return Thermal(part.title, air, case, limit, chosen.sinks.get(name.lower()), package.area)


def mean(t: np.ndarray, y: np.ndarray) -> float:
    """Over the time: the steps of a simulation differ."""
    span = t[-1] - t[0]
    return float(np.diff(t) @ (y[:-1] + y[1:])) / 2 / span if span > 0 else float(y[-1])


def powers(result: Result) -> list[Signal]:
    return [s for s in result.signals if s.kind == "power"]


def check(result: Result) -> list[str]:
    """Warnings about parts that get too hot, each at its worst temperature of the air."""
    worst: dict[str, tuple[float, float, float]] = {}
    for signal in powers(result):
        name = signal.base[2:-1]
        if name in result.thermal and len(signal.t) > 1:
            watts, air = mean(signal.t, signal.y), result.air(signal.run, name)
            hot = air + result.thermal[name].rise(watts, air)
            if hot > worst.get(name, (-1e9,))[0]:
                worst[name] = hot, watts, air
    found = []
    for name, (hot, watts, air) in worst.items():
        data = result.thermal[name]
        if hot > data.limit:
            text = f"{hot:.0f} °C" if hot < 1000 else "more than 1000 °C"
            title = f" ({data.title})" if data.title != name else ""
            found.append(f"{name}{title} would reach {text} if this goes on: {si(watts, 'W', 3)} at "
                         f"{air:g} °C around it. Its limit is {data.limit:g} °C, so it needs a "
                         f"{'better ' if data.sink else ''}heat sink or less power, or it is "
                         "the wrong part.")
    return found
