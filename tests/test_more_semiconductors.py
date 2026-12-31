"""Varactors, PIN diodes and NTC thermistors with the values of their datasheets."""

import re

import numpy as np
import pytest

from simplespice.library import library
from simplespice.simulate import simulate

PARTS = library().parts.values()
VARACTORS = [p for p in PARTS if p.kind == "Varactor" and re.search(r"(Skyworks|NXP|onsemi)$", p.info)]
PINS = [p for p in PARTS if p.kind == "PIN diode" and re.search(r"Skyworks|NXP|onsemi", p.info)]


def run(net, name):
    result = simulate(f"test\n{net}\n{library().models_for([name])}\n.end")
    return {s.name.lower(): s for s in result.signals}


def farads(name, volts, frequency="1Meg"):
    found = run(f"V1 k 0 DC {volts} AC 1\nX1 0 k {name}\n.ac lin 1 {frequency} {frequency}", name)
    found = found["i(v1)"]
    return abs(np.asarray(found.y)[0]) / (2 * np.pi * found.t[0])


def test_how_many():
    assert len(VARACTORS) == 71 and len(PINS) == 26


@pytest.mark.parametrize("part", VARACTORS, ids=lambda p: p.id)
def test_varactor(logic_sim, part):
    points = re.findall(r"([\d.]+) pF at ([\d.]+) V", part.info)
    assert len(points) == 2
    close = 0.16 if part.id in ("SMV1248", "SMV1253", "SMV1255") else 0.07
    for picofarads, volts in points:
        assert farads(part.value, volts) == pytest.approx(float(picofarads) * 1e-12, rel=close)


@pytest.mark.parametrize("name, volts, picofarads", [
    ("SMV1235", 4, 4.99), ("SMV1263", 1, 5.11), ("SMV1281", 10, 1.1), ("SMV1413", 2, 5.22),
    ("BB182", 2, 43.5), ("BB149A", 25, 2.2), ("BB201", 3, 60), ("BB184", 4, 5.5)])
def test_varactor_in_the_middle_of_its_range(logic_sim, name, volts, picofarads):
    assert farads(name, volts) == pytest.approx(picofarads * 1e-12, rel=0.07)


def test_varactor_with_a_large_signal(logic_sim):
    """The average current of a capacitor is zero, and the charge is the same after each period."""
    s = run("V1 k 0 SINE(5 3 1Meg)\nX1 0 k BB182\n.tran 0 5u 0 2n", "BB182")["i(v1)"]
    t = np.linspace(2e-6, 4e-6, 2001)
    y = np.interp(t, s.t, s.y)
    assert abs(y.mean()) < 0.01 * abs(y).max()
    assert abs(y).max() > 3e-4


@pytest.mark.parametrize("part", PINS, ids=lambda p: p.id)
def test_pin_diode(logic_sim, part):
    s = run(f"I1 0 a DC 10m AC 1\nX1 a 0 {part.value}\n.ac lin 1 100Meg 100Meg", part.value)["v(a)"]
    assert abs(np.asarray(s.y)[0]) == pytest.approx(part.specs["Rs10"], rel=0.05)
    picofarads = float(re.search(r"([\d.]+) pF", part.info)[1])
    assert farads(part.value, 20, "100Meg") == pytest.approx(picofarads * 1e-12, rel=0.1)


@pytest.mark.parametrize("name, ohms", [
    ("SMP1302", (15, 3, 1.5)), ("SMP1352", (11, 2, 1)), ("BAP64-02", (10, 2, 0.7)),
    ("BAP65-02", (1, 0.56, 0.35)), ("BAP70-03", (40, 5.4, 1.4))])
def test_pin_diode_over_the_current(logic_sim, name, ohms):
    for amps, expected in zip((1e-3, 10e-3, 100e-3), ohms, strict=True):
        s = run(f"I1 0 a DC {amps} AC 1\nX1 a 0 {name}\n.ac lin 1 100Meg 100Meg", name)["v(a)"]
        assert abs(np.asarray(s.y)[0]) == pytest.approx(expected, rel=0.12)


@pytest.mark.parametrize("name, celsius, ohms", [      # from the tables in the datasheets of Vishay
    ("NTCLE413E2472", 50, 1691.4), ("NTCLE413E2472", 85, 501.07), ("NTCLE413E2502", 0, 16312)])
def test_ntc_follows_the_table(logic_sim, name, celsius, ohms):
    s = run(f"I1 0 a 1u\nX1 a 0 {name}\n.temp {celsius}\n.tran 1m", name)["v(a)"]
    assert s.y[-1] * 1e6 == pytest.approx(ohms, rel=0.05)     # β is constant here
