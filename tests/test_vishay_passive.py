"""Tantalum and film capacitors and shunts of Vishay: every one against its values."""

import collections
import math

import numpy as np
import pytest

from simplespice.library import library
from simplespice.simulate import simulate

SERIES = ("293D", "593D", "597D", "TR3", "T55", "MKP1848", "MKT1820", "MKP385")
PARTS = [p for p in library().parts.values() if p.info.startswith("Vishay ")
         and p.info.split()[1].rstrip(",").removesuffix("C") in SERIES]
SHUNTS = [p for p in library().parts.values() if p.kind == "Shunt resistor"]
GROUP = 60


def groups(parts):
    return [pytest.param(parts[i:i + GROUP], id=parts[i].id) for i in range(0, len(parts), GROUP)]


def impedance(parts, commands):
    """Each part gets 1 A of its own, so its voltage is the impedance."""
    lines = [f"I{i} 0 n{i} AC 1\nX{i} n{i} 0 {p.value} {p.params}\nR{i} n{i} 0 1T"
             for i, p in enumerate(parts)]
    result = simulate("t\n" + "\n".join(lines) + "\n" + library().models_for({p.value for p in parts})
                      + f"\n{commands}\n.end")
    found = {s.name.lower(): s.y for s in result.signals}
    return [found[f"v(n{i})"] for i in range(len(parts))]


def test_how_many():
    count = collections.Counter(p.info.split()[1].rstrip(",") for p in PARTS)
    assert count["TR3"] > 600 and count["T55"] > 400 and count["293D"] > 300 and count["MKP385"] > 400
    assert len(SHUNTS) > 400


@pytest.mark.parametrize("parts", groups(PARTS))
def test_capacitor(logic_sim, parts):
    """The capacitance at 100 Hz, and the resistance where little else is left."""
    for part, z in zip(parts, impedance(parts, ".ac lin 1 100 100")):
        c, esr = part.specs["Cnom"], part.specs["ESR"]
        assert -z[0].imag * 200 * math.pi * c == pytest.approx(1, rel=0.02), part.id
        assert f"{part.specs['Vrat']:g} V" in part.info
        assert z[0].real >= 0.99 * esr
    for part, z in zip(parts, impedance(parts, ".ac dec 20 1k 100Meg")):
        assert np.min(z.real) == pytest.approx(part.specs["ESR"], rel=0.03), part.id


@pytest.mark.parametrize("name, microamps", [("TR3D107K016C0100", 16), ("593D107X9010C2TE3", 10)])
def test_leakage(logic_sim, name, microamps):
    part = library().parts[name]
    volts = part.specs["Vrat"]
    result = simulate(f"t\nV1 a 0 {volts}\nX1 a 0 {name}\n{library().models_for([name])}\n"
                      ".tran 1m\n.end")
    current = next(s.y[-1] for s in result.signals if s.name == "I(V1)")
    assert -current * 1e6 == pytest.approx(microamps, rel=0.02)


@pytest.mark.parametrize("parts", groups(SHUNTS))
def test_shunt(logic_sim, parts):
    for part, low, high in zip(parts,
                               impedance(parts, ".ac lin 1 10 10"),
                               impedance(parts, ".ac lin 1 1Meg 1Meg")):
        ohms = part.specs.get("Rnom", 0.01)
        nano = float(part.info.split("about ")[1].split()[0]) if part.specs else 2
        assert low[0].real == pytest.approx(ohms, rel=1e-3), part.id
        assert high[0].imag == pytest.approx(2 * math.pi * nano * 1e-3, rel=0.01), part.id


def test_shunt_gets_as_hot_as_the_datasheet_says():
    """With its rated power at 70 °C it reaches the temperature where no power is allowed."""
    for part in SHUNTS:
        if part.specs:
            air, _, limit = map(float, part.thermal.split())
            assert 70 + air * part.specs["P"] == pytest.approx(limit, abs=1), part.id


def test_tolerance_of_all_resistors_includes_shunts(logic_sim):
    name = "WSL2512R0100FEA"
    result = simulate(f"t\nI1 0 a 1\nX1 a 0 {name}\n{library().models_for([name])}\n"
                      "*@tolerance resistors 5%\n*@worstcase V(a) end\n.tran 1m\n.end")
    report = result.tolerance
    assert [row.name for row in report.rows] == ["X1 R"]
    assert (report.lowest, report.highest) == pytest.approx((0.0095, 0.0105), rel=1e-3)


@pytest.mark.parametrize("amps, hot", [(9.5, False), (14, True)])
def test_shunt_warns_when_it_gets_too_hot(logic_sim, amps, hot):
    """10 mΩ with 1 W at 70 °C: 10 A are allowed, 14 A are twice the power."""
    name = "WSL2512R0100FEA"
    result = simulate(f"t\nI1 0 a {amps}\nX1 a 0 {name}\n{library().models_for([name])}\n"
                      ".temp 70\n.tran 1m\n.end")
    assert any("hot" in text or "°C" in text for text in result.warnings) == hot
