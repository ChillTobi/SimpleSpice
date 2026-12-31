"""The inductors, beads and capacitors of Würth Elektronik: every one against its values."""

import math

import numpy as np
import pytest

from simplespice.library import library
from simplespice.simulate import simulate

PARTS = [p for p in library().parts.values() if p.id.startswith("WE_")]
GROUP = 60


def groups(kind):
    parts = [p for p in PARTS if p.kind == kind]
    return [pytest.param(parts[i:i + GROUP], id=f"{kind} {i}") for i in range(0, len(parts), GROUP)]


def impedance(parts, commands):
    """Each part gets 1 A of its own, so its voltage is the impedance."""
    lines = [f"I{i} 0 n{i} AC 1\nX{i} n{i} 0 {p.value}\nR{i} n{i} 0 1T" for i, p in enumerate(parts)]
    result = simulate("t\n" + "\n".join(lines) + "\n" + library().models_for({p.value for p in parts})
                      + f"\n{commands}\n.end")
    found = {s.name.lower(): s.y for s in result.signals}
    return [np.abs(found[f"v(n{i})"]) for i in range(len(parts))]


def test_how_many():
    assert len(PARTS) > 2000 and all("Wurth" in p.info for p in PARTS)


@pytest.mark.parametrize("parts", groups("Power inductor"))
def test_inductors(logic_sim, parts):
    for part, z in zip(parts, impedance(parts, ".ac dec 1 1 10k")):
        inductance, r = part.specs["Lnom"], part.specs["Rdc"]
        assert z[0] == pytest.approx(math.hypot(r, 2 * math.pi * inductance), rel=0.02), part.id
        assert z[-1] == pytest.approx(math.hypot(r, 2e4 * math.pi * inductance), rel=0.03), part.id


@pytest.mark.parametrize("parts", groups("Ferrite bead"))
def test_beads(logic_sim, parts):
    for part, z in zip(parts, impedance(parts, ".ac lin 1 100Meg 100Meg")):
        assert z[0] == pytest.approx(part.specs["Z100"], rel=0.03), part.id


@pytest.mark.parametrize("parts", [
    *groups("Electrolytic capacitor"), *groups("Ceramic capacitor"), *groups("Film capacitor")])
def test_capacitors(logic_sim, parts):
    # small capacitors need a higher frequency, or the insulation resistance matters
    f = 10_000 if parts[0].kind == "Ceramic capacitor" else 100
    for part, z in zip(parts, impedance(parts, f".ac lin 1 {f} {f}")):
        wanted = math.hypot(part.specs["ESR"], 1 / (2 * f * math.pi * part.specs["Cnom"]))
        assert z[0] == pytest.approx(wanted, rel=0.03), part.id


@pytest.mark.parametrize("name, left", [("WE_885012205029", 1.0), ("WE_885012108018", None),
                                        ("WE_885382209002", 0.41)])
def test_ceramic_with_voltage(logic_sim, name, left):
    """The capacitance at half of the rated voltage is the one in the description."""
    part = library().parts[name]
    share = int(part.info.split(" V about ")[1].split(" %")[0]) / 100
    half = part.specs["Vrat"] / 2
    result = simulate(f"t\nV1 a 0 DC {half} AC 1\nX1 a 0 {name}\n{library().models_for({name})}\n"
                      ".ac lin 1 100 100\n.end")
    current = next(np.abs(s.y[0]) for s in result.signals if s.name == "I(V1)")
    assert current / (200 * math.pi * part.specs["Cnom"]) == pytest.approx(share, abs=0.02)
    assert left is None or share == pytest.approx(left, abs=0.03)
