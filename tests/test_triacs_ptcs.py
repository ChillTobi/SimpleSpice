"""Triacs, AC switches, PTC thermistors and resettable fuses against the values of their makers."""

import re

import numpy as np
import pytest
from test_library import last, run

from simplespice.library import library

P = library().parts
OLD = ("PTC", "TRIAC", "PTCFUSE")
TRIACS = [p for p in P.values() if p.kind == "Triac" and p.id not in OLD and p.value == p.id
          and "gate current at most" in p.info]
FUSES = [p for p in P.values() if p.kind == "Resettable fuse" and p.id not in OLD]
CERAMIC = [p for p in FUSES if p.id.startswith("PTC")]


def named(*starts):
    return pytest.mark.parametrize("part", [p for p in P.values() if p.id.startswith(starts)],
                                   ids=lambda p: p.id)


def ohms(name, *celsius):
    found = []
    for t in celsius:
        s = run(f"I1 0 a 1u\nX1 a 0 {name}\n.temp {t}\n.tran 1u", name)["v(a)"]
        found.append(s.y[-1] * 1e6)
    return found


@pytest.mark.parametrize("part", TRIACS, ids=lambda p: p.id)
def test_triac(logic_sim, part):
    """Its largest gate current switches it on in both directions, half of the typical one does not."""
    gate = float(re.search(r"gate current at most ([\d.]+) mA", part.info)[1]) / 1e3
    volts, amps = 0.5 * part.specs["VDRM"], part.specs["ITrms"]

    def after(gate):                # one pulse into the gate, one out of it
        s = run(f"V1 s 0 SIN(0 {volts} 50)\nR1 s a {volts / amps}\n"
                f"I1 0 g PWL(0 0 3m 0 3.001m {gate} 3.1m {gate} 3.101m 0 13m 0 "
                f"13.001m {-gate} 13.1m {-gate} 13.101m 0)\nX1 a g 0 {part.value}\n"
                ".tran 0 25m 0 20u", part.value)["v(a)"]
        return np.interp([5e-3, 11.5e-3, 15e-3, 24e-3], s.t, s.y)
    off = after(0.5 * part.specs["IGT"])
    assert off[0] > 0.9 * volts and off[2] < -0.9 * volts
    on = after(1.5 * gate)
    assert 0.6 < on[0] < 2.2 and -2.2 < on[2] < -0.6
    assert on[1] < -0.3 * volts and on[3] > 0.8 * volts * np.sin(2 * np.pi * 50 * 4e-3)


@pytest.mark.parametrize("name, fourth", [
    ("BTA26-600B", True), ("BTA26-600BW", False), ("Z0109MN", True), ("T1220T-6I", False),
    ("T1225T-6I", True), ("BTA204-600E", False), ("BT136X-600E", True), ("ACST1035-7T", False)])
def test_fourth_quadrant(logic_sim, name, fourth):
    gate = float(re.search(r"gate current at most ([\d.]+) mA", P[name].info)[1]) / 1e3
    s = run(f"V1 s 0 -24\nR1 s a 24\nI1 0 g PULSE(0 {3 * gate} 1m 1u 1u 1m 1)\nX1 a g 0 {name}\n"
            ".tran 5m", name)
    assert (last(s, "v(a)") > -3) == fourth


@named("ACST")
def test_ac_switch_clamps(logic_sim, part):
    s = run(f"I1 0 a 1.5m\nR1 a 0 10Meg\nX1 a g 0 {part.value}\nR2 g 0 1k\n.tran 0 2m 0 200n",
            part.value)
    assert 850 < s["v(a)"].y.max() < 1000


@pytest.mark.parametrize("name, amps, volts", [       # largest values of the makers
    ("BTA26-600B", 35, 1.55), ("T405-600B", 5.5, 1.56), ("T1010H-6T", 14.1, 1.5),
    ("T4050-6PF", 60, 1.4), ("ACST410-8B", 5.6, 1.7), ("Z0103MN", 1.4, 1.6)])
def test_triac_on(logic_sim, name, amps, volts):
    s = run(f"I1 0 a {amps}\nI2 0 g 100m\nX1 a g 0 {name}\n.tran 1m", name)
    assert last(s, "v(a)") == pytest.approx(0.92 * volts, rel=0.06)


@pytest.mark.parametrize("name, amps, volts", [
    ("BTW69-1200", 100, 1.9), ("TN3015H-6T", 60, 1.6), ("16TTS12", 10, 1.4), ("70TPS16", 100, 1.4),
    ("X0202MN", 2.5, 1.45), ("TIC106A", 5, 1.7)])
def test_thyristor_on(logic_sim, name, amps, volts):
    s = run(f"I1 0 a {amps}\nI2 0 g 100m\nX1 a g 0 {name}\n.tran 1m", name)
    assert last(s, "v(a)") == pytest.approx(0.92 * volts, rel=0.06)


@pytest.mark.parametrize("name, table", [             # typical values in the tables of NXP
    ("KTY81_120", {-40: 567, 0: 815, 25: 1000, 50: 1209, 100: 1696}),
    ("KTY82_221", {0: 1613, 25: 1980, 100: 3357}),
    ("KTY83_110", {-40: 577, 0: 820, 25: 1000, 50: 1202, 100: 1670, 150: 2225}),
    ("KTY84_150", {-40: 359, 0: 498, 25: 603, 50: 722, 100: 1000, 150: 1334, 200: 1722, 300: 2624})])
def test_silicon_sensor(logic_sim, name, table):
    assert ohms(name, *table) == pytest.approx(list(table.values()), rel=0.02)
    assert ohms(name, 25)[0] == pytest.approx(P[name].specs["R25"], rel=0.01)


@pytest.mark.parametrize("name, cold", [("TMP63", 100e3), ("TMP64", 47e3)])
def test_linear_sensor(logic_sim, name, cold):
    low, mid, high = ohms(name, 24, 25, 26)
    assert mid == pytest.approx(cold, rel=0.001)
    assert (high - low) / 2 / mid == pytest.approx(6.4e-3, rel=0.01)


@named("PRF")
def test_overheat_sensor(logic_sim, part):
    cold, first, second = ohms(part.value, 25, *map(int, re.findall(r"at (\d+) °C", part.info)[1:]))
    assert cold == pytest.approx(part.specs["R25"], rel=0.02)
    unit = {"k": 1e3, "ohms": 1}
    listed = [float(a) * unit[b] for a, b in re.findall(r"([\d.]+) (k|ohms) at", part.info)]
    assert [first, second] == pytest.approx(listed[1:], rel=0.1)


@named("PTC_DIN")
def test_motor_sensor(logic_sim, part):
    """The limits of DIN 44081."""
    trip = part.specs["Tsw"] + 5
    cold, below, above, far = ohms(part.value, 20, trip - 5, trip + 5, trip + 15)
    assert 20 < cold < 250 and below < 550 and above > 1330 and far > 4000


def held(part, amps, volts, seconds):
    """The current at the end, from a source of so many volts through a resistor for so many amperes."""
    load = max(volts / amps - part.specs["R25"], 1e-3)
    s = run(f"V1 s 0 PWL(0 0 1m {volts})\nR1 s a {load}\nX1 a 0 {part.value}\n.tran 0 {seconds} 0 "
            f"{seconds / 500}", part.value)
    return -last(s, "i(v1)"), s


@pytest.mark.parametrize("part", [p for p in CERAMIC if "overload" in p.info], ids=lambda p: p.id)
def test_overload_protection(logic_sim, part):
    volts = part.specs["Vtrip"]
    amps, _ = held(part, part.specs["Ihold"], volts, 2000)
    assert amps > 0.75 * part.specs["Ihold"]                          # stays on
    amps, _ = held(part, 1.15 * part.specs["Itrip"], volts, 2000)
    assert amps < 0.35 * part.specs["Ihold"]                         # trips


@pytest.mark.parametrize("name, amps, seconds", [("PTCCL09H471DBE", 5.70 * 0.47, 1.7),
                                                 ("PTCCL07H211FBE", 3.40 * 0.21, 6.0)])
def test_trip_time(logic_sim, name, amps, seconds):
    """The examples in the datasheets of Vishay."""
    s = run(f"V1 s 0 PWL(0 0 1m 30)\nR1 s a {30 / amps - P[name].specs['R25']}\nX1 a 0 {name}\n"
            f".tran 0 {5 * seconds} 0 {seconds / 200}", name)["i(v1)"]
    tripped = s.t[np.argmax((s.t > 2e-3) & (-s.y < amps / 2))]
    assert tripped == pytest.approx(seconds, rel=0.5)


@named("PTCEL")
def test_inrush_limiter(logic_sim, part):
    """It carries its current for ever, and limits a short circuit by itself."""
    amps, _ = held(part, part.specs["Ihold"], 100, 2000)
    assert amps > 0.6 * part.specs["Ihold"]
    s = run(f"V1 a 0 PWL(0 0 1m 325)\nX1 a 0 {part.value}\n.tran 0 200 0 20m", part.value)["i(v1)"]
    assert -s.y.min() == pytest.approx(325 / part.specs["R25"], rel=0.1)
    assert -s.y[-1] < 0.05


@pytest.mark.parametrize("part", FUSES, ids=lambda p: p.id)
def test_resistance_when_cold(logic_sim, part):
    s = run(f"I1 0 a 1u\nX1 a 0 {part.value}\n.temp 25\n.tran 1m", part.value)
    assert last(s, "v(a)") * 1e6 == pytest.approx(part.specs["R25"], rel=0.05)
