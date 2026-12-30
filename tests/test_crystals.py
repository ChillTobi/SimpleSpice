"""Crystals, ceramic resonators and oscillators run at their frequency."""

import numpy as np
import pytest
from test_library import last, run

from simplespice.library import library

P = library().parts


def of(kind, prefix=""):
    return pytest.mark.parametrize("part", [p for p in P.values() if p.kind == kind and p.specs
                                            and p.id.startswith(prefix)], ids=lambda p: p.id)


def frequency(signal, level, start):
    t, y = signal.t, signal.y
    k = np.flatnonzero((y[:-1] < level) & (y[1:] >= level) & (t[1:] > start))
    edges = t[k] + (level - y[k]) / (y[k + 1] - y[k]) * (t[k + 1] - t[k])
    return (len(edges) - 1) / (edges[-1] - edges[0])


@pytest.mark.parametrize("part", [p for p in P.values() if p.kind == "Crystal"
                                  and p.id.startswith(("HC49", "X3", "X2", "TC26"))], ids=lambda p: p.id)
def test_crystal_with_its_load(logic_sim, part):
    """With the load capacitance in series, the resonance is at the printed frequency."""
    f, load = part.specs["F"], float(part.info.split("load of ")[1].split(" pF")[0])
    ohms = float(part.info.split("series resistance ")[1].split()[0])
    s = run(f"V1 a 0 AC 1\nX1 a b {part.value}\nC1 b c {load}p\nR1 c 0 1\n"
            f".ac lin 2001 {f * 0.9999} {f * 1.0001}", part.value)["v(c)"]
    assert s.t[np.argmax(abs(s.y))] == pytest.approx(f, rel=5e-6)
    assert ohms < 1 / abs(s.y).max() < 2.2 * ohms           # C0 and the load make it a bit larger


@of("Ceramic resonator")
def test_ceramic_resonator(logic_sim, part):
    """It starts fast and swings within 1 % of the frequency."""
    f = part.specs["F"]
    s = run(f"X1 i m 74HCU04\nR1 m i 1Meg\nR2 m b 100\nX2 i 0 b {part.value}\n"
            f"I1 0 i PULSE(0 1m 0.1u 1n 1n {0.4 / f} 1)\n.tran 0 {800 / f} 0 {0.02 / f}", part.value,
            "74HCU04")["v(i)"]
    assert np.ptp(s.y[s.t > 700 / f]) > 1.5
    assert frequency(s, 2.5, 700 / f) == pytest.approx(f, rel=0.01)


@pytest.mark.parametrize("inverter, crystal, volts, load, periods", [
    ("74HCU04", "HC49U_8M", 5, "27p", 4000), ("74LVC1GU04", "X3225_26M", 3.3, "12p", 8000)])
def test_crystal_oscillator_starts(logic_sim, inverter, crystal, volts, load, periods):
    f = P[crystal].specs["F"]
    stop = periods / f
    s = run(f"X1 i m {inverter}\nR1 m i 1Meg\nR2 m b 100\nX2 i b {crystal}\nC1 i 0 {load}\n"
            f"C2 b 0 {load}\nI1 0 i PULSE(0 1m 0.1u 1n 1n {0.4 / f} 1)\n.tran 0 {stop} 0 {0.02 / f}",
            inverter, crystal)["v(i)"]
    early, late = (np.ptp(s.y[(s.t > stop * a) & (s.t < stop * b)]) for a, b in ((.05, .07), (.95, 1)))
    assert late > 0.3 * volts and late > 5 * early
    assert frequency(s, volts / 2, 0.9 * stop) == pytest.approx(f, rel=1.5e-3)


def test_inverter_without_buffer_amplifies(logic_sim):
    def out(volts):
        return last(run(f"V1 a 0 {volts}\nX1 a y 74HCU04\nR1 y 0 1Meg\n.tran 1u", "74HCU04"), "v(y)")
    assert out(0) > 4.99 and out(5) < 0.01 and out(2.5) == pytest.approx(2.5, abs=0.02)
    assert 8 < (out(2.45) - out(2.55)) / 0.1 < 40


@of("Crystal oscillator")
def test_oscillator_modules(logic_sim, part):
    f, volts = part.specs["F"], 5 if part.specs["Vmin"] > 4 else 3.3
    s = run(f"V1 v 0 {volts}\nX1 e 0 o v {part.value}\nR1 o 0 10k\n.tran 0 {2e-6 + 20 / f}",
            part.value)["v(o)"]
    assert frequency(s, volts / 2, 2e-6) == pytest.approx(f, rel=2e-4)
    assert s.y.max() == pytest.approx(volts, rel=0.02) and abs(s.y.min()) < 0.05


def test_oscillator_can_be_switched_off(logic_sim):
    s = run("V1 v 0 3.3\nV2 e 0 PWL(0 3.3 5u 3.3 5.01u 0 7u 0 7.01u 3.3)\nX1 e 0 o v XO_10M\n"
            "R1 o 0 10k\n.tran 0 9.5u", "XO_10M")["v(o)"]
    swing = [np.ptp(s.y[(s.t > a) & (s.t < b)]) for a, b in ((3e-6, 4e-6), (5.2e-6, 7e-6), (9e-6, 1e-5))]
    assert swing == pytest.approx([3.3, 0, 3.3], abs=0.05)


@of("TCXO")
def test_tcxo(logic_sim, part):
    f = part.specs["F"]
    s = run(f"V1 v 0 3.3\nX1 0 o v {part.value}\nR1 o 0 10k\n.tran 0 {2e-6 + 40 / f}",
            part.value)["v(o)"]
    assert frequency(s, 0.6, 2e-6) == pytest.approx(f, rel=2e-3)
    assert np.ptp(s.y[s.t > 2e-6]) == pytest.approx(0.8, abs=0.04)


@pytest.mark.parametrize("volts, ppm", [(0, -100), (1.65, 0), (3.3, 100)])
def test_vcxo(logic_sim, volts, ppm):
    s = run(f"V1 v 0 3.3\nV2 c 0 {volts}\nX1 c 0 o v VCXO_12M288\nR1 o 0 10k\n.tran 0 20u",
            "VCXO_12M288")["v(o)"]
    assert (frequency(s, 1.65, 1e-6) / 12.288e6 - 1) * 1e6 == pytest.approx(ppm, abs=8)


@pytest.mark.parametrize("name, ohms, to, div, f", [
    ("LTC1799", "10k", "v", "0", 10e6), ("LTC1799", "10k", "v", "q", 1e6),
    ("LTC1799", "10k", "v", "v", 100e3), ("LTC1799", "3.32k", "v", "0", 30.1e6),
    ("LTC6906", "100k", "0", "0", 1e6), ("LTC6906", "1Meg", "0", "0", 100e3),
    ("LTC6906", "100k", "0", "q", 333e3)])
def test_oscillators_set_by_a_resistor(logic_sim, name, ohms, to, div, f):
    s = run(f"V1 v 0 5\nR1 s {to} {ohms}\nR3 q 0 1T\nX1 v 0 s {div} o {name}\nR2 o 0 10k\n"
            f".tran 0 {15 / f}", name)["v(o)"]
    assert frequency(s, 2.5, 1 / f) == pytest.approx(f, rel=0.01)
