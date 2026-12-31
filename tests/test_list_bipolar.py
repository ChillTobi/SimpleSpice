"""Bipolar transistors, diodes and LEDs with the values of LTspice's lists."""
import re

import numpy as np
import pytest
from test_library import last

from simplespice.library import FOLDER, library
from simplespice.simulate import simulate

LISTS = ("list_bipolar.lib", "list_diodes.lib")
NAMES = [re.findall(r"(?m)^\.model (\S+)", (FOLDER / name).read_text(encoding="utf-8"))
         for name in LISTS]
BIPOLAR, DIODES = ([library().parts[name] for name in names] for names in NAMES)
UNITS = {"m": 1e-3, "µ": 1e-6, "": 1}


def run(circuit, name, analysis=".tran 1u 10u"):
    return simulate(f"t\n{circuit}\n{library().models_for([name])}\n{analysis}\n.end")


def test_all_are_there():
    assert len(BIPOLAR) == 253 and len(DIODES) == 105
    kinds = {part.kind for part in DIODES}
    assert kinds == {"Diode", "Schottky diode", "Zener diode", "LED", "Varactor"}


@pytest.mark.parametrize("part", BIPOLAR, ids=lambda p: p.id)
def test_speed(logic_sim, part):
    """The current gain is 1 at the transit frequency, at a tenth of the largest current."""
    sign = 1 if part.kind.startswith("NPN") else -1
    amps, goal = part.specs["IC"] / 10, part.specs["fT"]
    # the emitter source sets the current, for the signal the emitter is grounded
    s = run(f"V1 c 0 {sign * 5}\nQ1 c b e {part.value}\nI1 e 0 {sign * amps}\nC1 e 0 1\n"
            "L1 b 0 1k\nI2 0 b AC 1", part.value, ".ac dec 20 1meg 100g")["I(V1)"]
    gain = np.abs(s.y)
    unity = float(np.interp(0, -np.log(gain), np.log(s.t)))
    assert np.exp(unity) == pytest.approx(goal, rel=0.15)


@pytest.mark.parametrize("part", BIPOLAR, ids=lambda p: p.id)
def test_base_voltage(logic_sim, part):
    sign = 1 if part.kind.startswith("NPN") else -1
    base = part.specs["IC"] / 10 / part.specs["hFE"]
    s = run(f"V1 c 0 {sign * 5}\nI1 0 b {sign * base}\nQ1 c b 0 {part.value}", part.value)
    assert 0.5 < sign * last(s, "V(b)") < 0.95


@pytest.mark.parametrize("part", [p for p in DIODES if p.kind in ("LED", "Zener diode")],
                         ids=lambda p: p.id)
def test_voltage(logic_sim, part):
    volts, amps, unit = re.search(r"([\d.]+) V at ([\d.]+) ([mµ]?)A", part.info).groups()
    nodes = "a 0" if part.kind == "LED" else "0 a"
    s = run(f"I1 0 a {float(amps) * UNITS[unit]}\nD1 {nodes} {part.value}", part.value)
    assert last(s, "V(a)") == pytest.approx(float(volts), rel=0.02)


@pytest.mark.parametrize("part", [p for p in DIODES if p.kind == "Diode"], ids=lambda p: p.id)
def test_leakage(logic_sim, part):
    """The fast rectifiers hold their voltage nearly without a current."""
    s = run(f"V1 k 0 {part.specs['VR'] * 0.95}\nD1 0 k {part.value}", part.value)
    assert abs(last(s, "I(V1)")) < 50e-6
    s = run(f"I1 0 a {part.specs['IF']}\nD1 a 0 {part.value}", part.value)
    assert last(s, "V(a)") == pytest.approx(part.specs["VF"], rel=0.02)


def test_varactor(logic_sim):
    s = run("V1 k 0 DC 4 AC 1\nD1 0 k MV2201", "MV2201", ".ac dec 2 1meg 10meg")["I(V1)"]
    assert abs(s.y[0]) / (2 * np.pi * s.t[0]) == pytest.approx(6.8e-12, rel=0.05)
