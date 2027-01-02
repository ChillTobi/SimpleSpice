"""Component types: the parts behave as the values say that they are searched by."""

import json
import re

import pytest

from simplespice.library import KINDS, SPECS, library, symbols
from simplespice.schematic import Schematic
from simplespice.simulate import simulate

PARTS = [p for p in library().parts.values() if p.kind and p.specs]


def of(*kinds):
    return pytest.mark.parametrize("part", [p for p in PARTS if p.kind in kinds], ids=lambda p: p.id)


def run(circuit, part, end="1u"):
    result = simulate(f"t\n{circuit}\n{library().models_for([part.value])}\n.tran {end}\n.end")
    # a short test: that the part would get too hot in the long run does not matter
    assert not [w for w in result.warnings if "if this goes on" not in w]
    return {s.name.lower(): float(s.y[-1]) for s in result.signals}


def bjt(part, nodes="c b 0"):
    return f"{'X' if library().is_subckt(part.value) else ''}Q1 {nodes} {part.value}"


def test_kinds():
    for name, kind in KINDS.items():
        generic = library().parts[kind.generic]
        assert generic.kind == name and all(spec in SPECS for spec in kind.specs)
        assert 1 <= len(kind.specs) <= 8                        # a search, not a data sheet
    for part in library().parts.values():
        assert set(part.specs) <= set(KINDS[part.kind].specs if part.kind else ())
    # rare arrangements of windings have one real part, besides the one with values of your own
    single = ("P-JFET", "RGB LED, common cathode", "Optocoupler, two channels",
              "Adjustable negative regulator", "Transformer 1 prim. CT, 1 sec. CT, aux",
              "Transformer 1 prim., 1 sec. CT, 1 sec., aux", "Transformer 2 prim., 1 sec., aux",
              "Transformer 2 prim., 4 sec.", "Transformer 2 prim., 4 sec., aux")
    assert all(sum(p.kind == kind for p in PARTS) > 1 for kind in KINDS if kind not in single)


@of("NPN transistor", "PNP transistor", "NPN Darlington", "PNP Darlington")
def test_current_gain(logic_sim, part):
    """The best gain is somewhere between a hundredth and a third of the largest current."""
    sign = 1 if part.kind.startswith("NPN") else -1
    best = 0
    for share in (0.01, 0.03, 0.1, 0.3, 0.6):
        base = part.specs["IC"] * share / part.specs["hFE"]
        s = run(f"I1 0 b {sign * base}\nV1 c 0 {sign * 5}\n{bjt(part)}", part)
        best = max(best, sign * s["ic(q1)"] / base)
        if share < 0.1:                     # the resistors in a Darlington take the base current
            continue
        assert 0.4 < sign * s["v(b)"] < (2.6 if "Darl" in part.kind else 1.6)
    assert best == pytest.approx(part.specs["hFE"], rel=0.4)


@of("NPN transistor", "PNP transistor", "NPN Darlington", "PNP Darlington")
def test_saturation(logic_sim, part):
    sign, darlington = (1 if part.kind.startswith("NPN") else -1), "Darl" in part.kind
    amps = part.specs["IC"] * 0.2
    forced = 250 if darlington else min(10, part.specs["hFE"] / 3)      # a TV line transistor: 12
    s = run(f"I1 0 b {sign * amps / forced}\nI2 0 c {sign * amps}\n{bjt(part)}",
            part, "1m")
    low, high = (0.5, 1.3) if darlington else (0.005, 0.8)
    assert low < sign * s["v(c)"] < high


@of("N-MOSFET", "P-MOSFET")
def test_mosfet(logic_sim, part):
    if part.specs["VGSth"] < 0:
        pytest.skip("conducts without a gate voltage, see test_transistors.py")
    sign, gate = (1 if part.kind[0] == "N" else -1), 10
    if part.specs["VGSth"] < 1 or part.id == "CSD17313Q2":
        gate = 4.5
    if stated := re.search(r"Ω at ([\d.]+) V", part.info):
        gate = float(stated.group(1))
    if "SiC" in part.info:                  # they need more
        gate = 20 if "20 V" in part.info else 18
    # gallium nitride is modelled as several parts
    line = f"X1 d g 0 {part.value}" if library().is_subckt(part.value) else f"M1 d g 0 0 {part.value}"
    if "RDSon" in part.specs:               # those for radio have none, see test_radio.py
        amps = part.specs.get("ID", 0.25 / part.specs["RDSon"]) / 5
        s = run(f"V1 g 0 {sign * gate}\nI1 0 d {sign * amps}\n{line}", part)
        assert sign * s["v(d)"] / amps == pytest.approx(part.specs["RDSon"], rel=0.35)
    s = run(f"I1 0 d {sign * 250e-6}\n{line.replace(' g ', ' d ')}", part, "10m")
    # those for 10 V: 2 to 4 V in the datasheet
    assert sign * s["v(d)"] == pytest.approx(part.specs["VGSth"], rel=0.36)


@pytest.mark.parametrize("name", ["IRF540N", "CSD19536KCS", "AO3401A"])
def test_mosfet_breaks_through(logic_sim, name):
    part = library().parts[name]
    sign = 1 if part.kind[0] == "N" else -1
    s = run(f"I1 0 d {sign * 1e-3}\nM1 d 0 0 0 {name}", part, "10m")
    assert part.specs["VDS"] < sign * s["v(d)"] < 1.25 * part.specs["VDS"]


@of("N-JFET", "P-JFET")
def test_jfet(logic_sim, part):
    sign = 1 if part.kind[0] == "N" else -1
    s = run(f"V1 d 0 {sign * 15}\nJ1 d 0 0 {part.value}", part)
    assert sign * s["id(j1)"] == pytest.approx(part.specs["IDSS"], rel=0.3)
    s = run(f"V1 d 0 {sign * 15}\nV2 g 0 {-sign * part.specs['VGSoff'] * 1.05}\nJ1 d g 0 {part.value}",
            part)
    assert abs(s["id(j1)"]) < part.specs["IDSS"] / 1000


@of("Diode", "Schottky diode", "LED")
def test_diode(logic_sim, part):
    if part.kind == "LED":       # not every list has the largest current of an LED
        amps = 0.1 if part.id == "TSAL6200" else 0.02
    else:
        amps = part.specs["IF"]
    s = run(f"I1 0 a {amps}\nD1 a 0 {part.value}", part)
    assert s["v(a)"] == pytest.approx(part.specs["VF"], abs=0.02)
    if "VR" in part.specs:
        s = run(f"V1 0 a {part.specs['VR'] * 0.9}\nD1 a 0 {part.value}", part)
        assert abs(s["i(d1)"]) < 5e-3


@pytest.mark.parametrize("name, amps, volts", [       # read from the curves in the datasheets
    ("UF4007", 1, 1.3), ("MUR120", 1, 0.825), ("BAS16", 10e-3, 0.735), ("1N5408", 3, 0.92),
    ("BAT54", 10e-3, 0.35), ("SS14", 1, 0.47), ("SS34", 3, 0.47), ("1N5817", 1, 0.42),
    ("MBR1045", 10, 0.6), ("SB560", 5, 0.6), ("LEDRED", 20e-3, 2.0), ("LEDBLUE", 20e-3, 3.2)])
def test_forward_voltage(logic_sim, name, amps, volts):
    s = run(f"I1 0 a {amps}\nD1 a 0 {name}", library().parts[name])
    assert s["v(a)"] == pytest.approx(volts, abs=0.05)


def drawing(symbol, value, wires=""):
    return Schematic.parse(f"""Version 4
SHEET 1 880 680
{wires}SYMBOL {symbol} 0 0 R0
SYMATTR InstName Q1
SYMATTR Value {value}
FLAG 0 1000 0
""")


def test_darlington_in_a_drawing(logic_sim):
    """A transistor that is a subcircuit has a current too, and hides its inner nets."""
    sheet = drawing("npnd", "TIP122")
    lines = sheet.netlist().text.splitlines()
    assert next(line for line in lines if "TIP122" in line).startswith("XQ1 ")
    text = f"t\nV1 c 0 10\nI1 0 b 1m\nXQ1 c b 0 TIP122\n{library().models_for(['TIP122'])}\n"
    result = simulate(text + ".tran 1m\n.end")
    names = [s.name for s in result.signals]
    assert "Ic(Q1)" in names and not [n for n in names if "." in n]
    result = simulate(text.replace("I1 0 b 1m", "I1 0 b 1m AC 1m") + ".ac dec 5 1 1k\n.end")
    assert abs(result["Ic(Q1)"].y[0]) > 1


def test_unknown_model_is_reported():
    warnings = drawing("npn", "XYZ99").netlist().warnings
    assert any("XYZ99 is not in the library" in w and w.startswith("Q1") for w in warnings)
    assert not any("not in the library" in w for w in drawing("npn", "BC547").netlist().warnings)


def test_offers():
    """Only addresses of manufacturers are in the program, and no models of theirs."""
    for key, offer in library().offers.items():
        assert offer.url.startswith(("https://www.onsemi.com/", "https://www.ti.com/"))
        assert library().parts[key].kind
    path = library().__class__.__module__.replace(".", "/")
    assert path and "Copyright" not in json.dumps(library().models)


def test_parts_of_a_type_can_replace_each_other():
    """The list of a component offers the family of its generic part, if the pins are the same."""
    def pins(part):
        return sorted(pin.name.lower() for pin in symbols().get(part.symbol).pins)

    parts = library().parts
    for part in parts.values():
        generic = parts[KINDS[part.kind].generic] if part.kind else part
        assert part.family == generic.family or pins(part) != pins(generic), part.id
