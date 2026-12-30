"""Warns when a part of the library gets a supply voltage that its datasheet does not allow.

The models work at any voltage, the real parts do not.
"""

from __future__ import annotations

from typing import TYPE_CHECKING

import numpy as np

from .library import CLONE, library
from .logic import logical_lines, number
from .units import si

if TYPE_CHECKING:
    from .simulate import Result

TOLERANCE = 0.01                # a supply of 5.5 V may be 5.501 V in the simulation
# their supply is the parameter VCC
LOGIC = {"74hct": (4.5, 5.5), "74hc": (2.0, 6.0), "cd4": (3.0, 18.0), "74ahct": (4.5, 5.5),
         "74ahc": (2.0, 5.5), "74act": (4.5, 5.5), "74ac": (2.0, 6.0), "74ls": (4.75, 5.25),
         "74lvc1": (1.65, 5.5), "74lvc2g": (1.65, 5.5), "74lvc": (1.65, 3.6)}


def check_supplies(netlist: str, result: Result) -> list[str]:
    lines = [line.text for line in logical_lines(netlist)[1]]
    signals = {s.name.lower(): s.y for s in result.signals if s.kind == "voltage"}
    headers = {" ".join(line.lower().split()) for line in lines
               if line[:7].lower() == ".subckt"}
    parts = {p.value.lower(): p for p in library().parts.values() if p.supply}
    found, inside = [], False
    for line in lines:
        words = line.split()
        inside = words[0].lower() == ".subckt" or inside and words[0].lower() != ".ends"
        if inside or words[0][0] not in "xX":
            continue
        nodes = [w for w in words[1:] if "=" not in w and w.lower() != "params:"]
        model = nodes.pop().lower().split(CLONE)[0] if nodes else ""
        name = words[0][1:] if words[0][1:2].isalpha() else words[0]
        if model in parts:
            header = library().header(model)
            if " ".join(header) not in headers:
                continue                            # another model with the same name
            pins = [pin for pin in header[2:] if "=" not in pin and pin != "params:"]
            nets = dict(zip(pins, nodes))
            one, two, low, high = parts[model].supply.split()
            values = [0.0 if nets[pin] == "0" else signals.get(f"v({nets[pin].lower()})")
                      for pin in (one, two) if pin in nets]
            if len(values) < 2 or any(v is None for v in values):
                continue
            volts = np.asarray(values[0] - values[1])
            highest = float(volts.max())
            found += _message(name, parts[model].title, highest, float(low), float(high),
                              one if one == "in" and two == "out" else "")
        elif family := next((f for f in LOGIC if model.startswith(f)), None):
            text = next((w.split("=")[1] for w in words if w.lower().startswith("vcc=")),
                        "3.3" if family.startswith("74lvc") else "5")
            try:
                found += _message(name, model.upper(), number(text), *LOGIC[family])
            except ValueError:
                pass                                # a formula
    return found


def _message(name: str, title: str, volts: float, low: float, high: float,
             difference: str = "") -> list[str]:
    what = "voltage between IN and OUT" if difference else "supply voltage"
    if volts > high * (1 + TOLERANCE):
        return [f"{name} ({title}): the {what} reaches {si(volts, 'V', 3)}. The datasheet allows "
                f"at most {high:g} V, a real part may be destroyed."]
    if volts < low * (1 - TOLERANCE):
        return [f"{name} ({title}): the {what} is only {si(volts, 'V', 3)}. The datasheet asks "
                f"for at least {low:g} V, a real part may not work."]
    return []
