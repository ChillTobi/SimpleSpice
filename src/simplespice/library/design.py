"""Parts that the user has drawn: a symbol, a netlist, and which pin belongs to which net.

The netlist is either a complete ``.subckt`` or just its inside, such as ``R1 in out 1k``. As files
for LTspice a part is a symbol (.asy) and a model (.lib) with the same name.
"""

from __future__ import annotations

import re
from collections.abc import Collection
from dataclasses import dataclass, field, replace
from pathlib import Path

from ..symbols import Symbol, parse_symbol, read_text, symbol_text
from .modelfile import ModelFileError, _lines, bundle, main_models, read_models

GROUND = "0"
# Devices with a fixed number of nodes. Transistors and subcircuits have a model behind them.
_NODES = {**dict.fromkeys("RCLVIDBFHW", 2), **dict.fromkeys("EGST", 4), "A": 8}
_FORMULA = re.compile(r"^(value|v|i|table|poly|laplace)\b", re.I)


class DesignError(ValueError):
    """What is still missing or wrong, for the user."""


@dataclass
class Design:
    title: str = ""
    type: str = ""                  # component type: one of KINDS, or any other text
    group: str = "My parts"         # the library, a category in the list of parts
    author: str = ""
    date: str = ""                  # 2026-12-31
    info: str = ""
    letter: str = "U"               # of the reference: U1, U2, ...
    params: str = ""                # "R=1k C=1n", can be changed in every drawing
    netlist: str = ""
    symbol: Symbol = field(default_factory=lambda: Symbol(""))
    nets: list[str] = field(default_factory=list)       # by pin; "" is not connected

    def to_dict(self) -> dict:
        found = {k: v for k, v in vars(self).items() if k != "symbol"}
        return found | {"symbol": symbol_text(self.symbol)}

    @staticmethod
    def from_dict(data: dict) -> Design:
        symbol = parse_symbol("", data["symbol"])
        symbol.name = symbol.attributes.get("Value", "")
        return Design(**(data | {"symbol": symbol}))


def is_complete(netlist: str) -> bool:
    """A whole .subckt, and not only its inside."""
    return bool(re.search(r"^\s*\.subckt\s", netlist, re.I | re.M))


def main_model(netlist: str, title: str = ""):
    models = read_models(netlist)
    found = [m for m in main_models(models) if m.type == "SUBCKT"]
    if not found:
        raise DesignError("The netlist has no .subckt that could be the part.")
    return models, next((m for m in found if m.name.lower() == title.lower()), found[0])


def nets(netlist: str, known: Collection[str] = ()) -> list[str]:
    """The nets that a pin can be connected to. ``known``: names of models, in lower case."""
    if not netlist.strip():
        return []
    if is_complete(netlist):
        try:
            return list(main_model(netlist)[1].pins)
        except ValueError:
            return []
    lines, _ = _lines(netlist)
    models = set(known) | {line.split()[1].lower() for line in lines
                           if line.lower().startswith(".model") and len(line.split()) > 1}
    found: dict[str, str] = {}
    for line in lines:
        words = line.replace("(", " ( ").split() if line[0] in "tT" else line.split()
        letter = words[0][0].upper()
        if letter in "QMJ":
            end = next((i for i, w in enumerate(words) if i > 2 and w.lower() in models), None)
            count = (end or (min(len(words) - 1, 5) if letter == "M" else 4)) - 1
        elif letter == "X":
            plain = [w for w in words[1:] if "=" not in w and w.lower() != "params:"]
            count = len(plain) - 1
        else:
            count = _NODES.get(letter, 0)
            if letter in "EG" and len(words) > 3 and _FORMULA.match(words[3]):
                count = 2
        for net in words[1:1 + max(0, count)]:
            if net.lower() not in ("0", "gnd"):
                found.setdefault(net.lower(), net)
    return list(found.values())


def _parameters(line: str) -> str:
    """ "R=1k C=1n" of a .subckt line."""
    return " ".join(f"{name}={value}" for name, value in
                    re.findall(r"(\w+)\s*=\s*(\{[^}]*\}|\S+)", line))


def build(design: Design, key: str) -> str:
    """The model for ngspice, with the pins in the order of the symbol."""
    pins = design.symbol.pins
    if not pins:
        raise DesignError("The part has no pins yet.")
    places = [(p.x, p.y) for p in pins]
    if len(set(places)) < len(places):
        raise DesignError("Two pins are at the same place.")
    lines = design.netlist.strip()
    if not lines:
        raise DesignError("The netlist is empty.")
    chosen = [n.lower() for n in design.nets] + [""] * (len(pins) - len(design.nets))
    if not any(chosen):
        raise DesignError("No pin is connected to a net of the netlist yet.")
    complete = is_complete(lines)
    if complete:
        models, main = main_model(lines, design.title)
        ports = [p.lower() for p in main.pins]
        missing = [p for p in main.pins if p.lower() not in chosen]
        if missing:
            raise DesignError(f"No pin is connected to {', '.join(missing)} of the netlist.")
        params = _parameters(main.text.split("\n", 1)[0])
    else:
        ports = [n for n in dict.fromkeys(chosen) if n not in ("", "0", "gnd")]
        if not ports:
            raise DesignError("Connect at least one pin to a net that is not ground.")
        known = {n.lower() for n in nets(lines)}
        params = _parameters(design.params)
        for net in ports:
            if net not in known and not re.search(rf"\b{re.escape(net)}\b", lines, re.I):
                raise DesignError(f"The net {net} is not in the netlist.")
        head = f".subckt {key}_NETS {' '.join(ports)}" + (f" params: {params}" if params else "")
        models = read_models(f"{head}\n{lines}\n.ends\n")
        main = next(m for m in models if m.name == f"{key}_NETS")
    if sorted(chosen) == sorted(ports):                 # one pin for every net
        return bundle(models, main, key, [ports.index(net) for net in chosen])
    # A net with several pins, ground, or a pin without a net: a second subcircuit around it.
    first: dict[str, str] = {}
    around = []
    for i, net in enumerate(chosen, 1):
        if net in ("0", "gnd"):
            around.append(f"R{i} p{i} 0 1m")
        elif not net:
            around.append(f"R{i} p{i} 0 1T")
        elif net in first:
            around.append(f"R{i} p{i} {first[net]} 1m")
        else:
            first[net] = f"p{i}"
    names = [match for match in re.findall(r"(\w+)=", params)]
    call = " ".join([f"X1 {' '.join(first[p] for p in ports)} {main.name}",
                     *(f"{n}={{{n}}}" for n in names)])
    outer = "\n".join([f".subckt {key}_PINS " + " ".join(f"p{i + 1}" for i in range(len(pins)))
                       + (f" params: {params}" if params else ""), call, *around, ".ends"])
    wrapper = read_models(outer)[0]
    return bundle([*models, wrapper], wrapper, key)


def test_netlist(design: Design, key: str, models: str) -> str:
    """The part with a resistor at each pin, to see whether ngspice accepts it."""
    n = len(design.symbol.pins)
    return "\n".join(["* test of a part", f"XU1 {' '.join(f't{i}' for i in range(n))} {key}",
                      *(f"Rt{i} t{i} 0 1Meg" for i in range(n)), models, ".tran 0 1u", ".end"])


test_netlist.__test__ = False       # not a test for pytest

# -- files for LTspice ---------------------------------------------------------------
_NOTES = (("title", "Part"), ("type", "Type"), ("group", "Library"), ("author", "Author"),
          ("date", "Date"), ("info", "Description"), ("letter", "Reference"))


def export(design: Design, key: str, model: str, folder: Path) -> tuple[Path, Path]:
    """Writes name.asy and name.lib, and returns the two paths."""
    symbol = replace(design.symbol, attributes=design.symbol.attributes | {
        "Prefix": "X", "Value": key, "ModelFile": f"{key}.lib", "Description": design.info})
    notes = [f"* {label}: {getattr(design, name)}" for name, label in _NOTES if getattr(design, name)]
    paths = folder / f"{key}.asy", folder / f"{key}.lib"
    paths[0].write_text(symbol_text(symbol), encoding="utf-8", newline="\n")
    paths[1].write_text("\n".join(["* Made with SimpleSpice", *notes, model]) + "\n",
                        encoding="utf-8", newline="\n")
    return paths


def import_symbol(path: Path) -> Design:
    """An .asy file, with the model beside it if there is one."""
    symbol = parse_symbol(path.stem, read_text(path))
    if not symbol.pins and not symbol.shapes:
        raise DesignError("There is no symbol in this file.")
    given = symbol.attributes
    design = Design(title=path.stem, info=symbol.description, symbol=symbol)
    names = [given.get("ModelFile", ""), given.get("SpiceModel", "")]
    names += [path.stem + end for end in (".lib", ".sub", ".mod", ".cir")]
    for name in names:
        beside = path.parent / re.split(r"[\\/]+", name)[-1]
        if not re.search(r"\.\w+$", name) or not beside.is_file():
            continue
        text = read_text(beside)
        for name, label in _NOTES:
            if match := re.search(rf"^\* {label}: (.+)$", text, re.M):
                setattr(design, name, match[1].strip())
        try:
            wanted = given.get("SpiceModel") or given.get("Value", "")
            _, main = main_model(text, wanted.split(" ")[0])
        except (ModelFileError, DesignError):
            continue
        design.netlist = re.sub(r"^\* (Made with SimpleSpice|(%s): .*)\n" % "|".join(
            label for _, label in _NOTES), "", text, flags=re.M).strip() + "\n"
        design.nets = [main.pins[p.order - 1] if 0 < p.order <= len(main.pins) else ""
                       for p in symbol.pins]
        break
    symbol.pins = [replace(p, order=i) for i, p in enumerate(symbol.pins, 1)]
    return design
