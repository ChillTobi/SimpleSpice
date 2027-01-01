"""Optocouplers, thyristors, bridges, TVS diodes and everyday parts do what they should."""

import re

import numpy as np
import pytest
from test_74hc import edge
from test_library import last, run

from simplespice.library import library

PARTS = list(library().parts.values())


def of(*kinds):
    return pytest.mark.parametrize("part", [p for p in PARTS if p.kind in kinds and p.specs],
                                   ids=lambda p: p.id)


@of("Optocoupler", "Optocoupler with base pin")
def test_current_transfer_ratio(logic_sim, part):
    base = " b" if "base" in part.kind else ""
    amps = float(re.search(r"at ([\d.]+) mA", part.info)[1]) / 1e3

    def ratio(current):
        s = run(f"I1 0 a {current}\nV1 c 0 5\nX1 a 0 c 0{base} {part.value}\nR9 b 0 1T\n.tran 1m",
                part.value)
        return -last(s, "i(v1)") / current * 100
    assert ratio(amps) == pytest.approx(part.specs["CTR"], rel=0.06)
    assert 0.35 < ratio(1e-3) / ratio(10e-3) < 0.7          # the datasheets: about half
    s = run(f"I1 0 a 10m\nI2 0 c {0.25 * part.specs['CTR'] / 1e4}\nX1 a 0 c 0{base} {part.value}\n"
            "R9 b 0 1T\n.tran 1m", part.value)
    assert last(s, "v(c)") < 0.4 and last(s, "v(a)") == pytest.approx(1.2, abs=0.12)


def test_optocoupler_speed(logic_sim):
    """Vishay: 3 us on, 2.3 us off with 75 ohms at 10 mA."""
    s = run("V1 p 0 5\nI1 0 a PULSE(0 10m 10u 10n 10n 50u 1)\nX1 a 0 p e SFH617A-3\nR1 e 0 75\n"
            ".tran 0 100u 0 0.1u", "SFH617A-3")
    y = s["v(e)"]
    top = np.interp(59e-6, y.t, y.y)
    assert edge(y, 0.9 * top, 10e-6) - 10e-6 == pytest.approx(3e-6, rel=0.5)
    assert edge(y, 0.1 * top, 60e-6) - 60e-6 == pytest.approx(2.3e-6, rel=0.5)


def test_6n137(logic_sim):
    s = run("V1 p 0 5\nI1 0 a PULSE(0 7.5m 200n 5n 5n 200n 1)\nX1 a 0 p en o 0 6N137\nR1 p o 350\n"
            "C1 o 0 15p\nR9 en 0 1T\n.tran 0 700n 0 1n", "6N137")
    y = s["v(o)"]
    assert np.interp([190e-9, 390e-9, 690e-9], y.t, y.y) == pytest.approx([5, 0.3, 5], abs=0.3)
    assert edge(y, 1.5, 200e-9) - 200e-9 == pytest.approx(50e-9, abs=20e-9)


@of("Thyristor")
def test_thyristor(logic_sim, part):
    """Off until a gate pulse, on until the current ends, and off again in the other direction."""
    igt = part.specs["IGT"]
    load = max(50, 150 / part.specs["ITrms"])
    volts = min(100, 0.9 * part.specs["VDRM"])
    s = run(f"V1 a 0 SINE(0 {volts} 50)\nR1 a b {load}\nX1 b g 0 {part.value}\n"
            f"I1 0 g PULSE(0 {3 * igt + 1e-3} 3m 1u 1u 100u 20m)\n.tran 0 40m 0 20u", part.value)
    i = s["v(a)"].y - s["v(b)"].y
    t = s["v(b)"].t
    assert np.interp([2.9e-3, 15e-3, 22.9e-3], t, i) == pytest.approx([0, 0, 0], abs=0.1)
    assert np.interp([5e-3, 9e-3, 25e-3], t, s["v(b)"].y) == pytest.approx([0.95, 0.9, 0.95], abs=0.25)


def test_thyristor_needs_enough_gate_current(logic_sim):
    for factor, on in ((0.7, False), (1.5, True)):
        s = run(f"V1 a 0 24\nR1 a b 20\nX1 b g 0 TYN612\nI1 0 g PULSE(0 {factor * 8.5e-3} 1m 1u 1u 1m)\n"
                ".tran 5m", "TYN612")
        assert (last(s, "v(b)") < 2) == on


@pytest.mark.parametrize("name, delay", [("BTA16-600B", 5e-3), ("BT136-600", 2e-3), ("TRIAC", 7e-3)])
def test_triac_dimmer(logic_sim, name, delay):
    s = run(f"V1 a 0 SINE(0 325 50)\nR1 a b 100\nX1 b g 0 {name}\n"
            f"V2 h 0 PULSE(0 -10 {delay} 1u 1u 200u 10m)\nR2 h g 100\n.tran 0 40m 0 20u", name)
    t, i = s["v(b)"].t, (s["v(a)"].y - s["v(b)"].y) / 100
    assert np.interp([delay - 1e-4, delay + 1e-2 - 1e-4], t, i) == pytest.approx([0, 0], abs=0.01)
    after = delay + 5e-4
    peak = 3.25 * np.sin(2 * np.pi * 50 * after)
    assert np.interp([after, after + 10e-3], t, i) == pytest.approx([peak, -peak], abs=0.03)


def test_diac_and_triac_as_a_dimmer(logic_sim):
    s = run("V1 a 0 SINE(0 325 50)\nR1 a b 100\nX1 b g 0 BTA06-600C\nR2 b c 100k\nC1 c 0 100n\n"
            "X2 c g DB3\n.tran 0 60m 0 20u", "BTA06-600C", "DB3")
    y = s["v(c)"]
    assert 30 < y.y[y.t > 20e-3].max() < 34
    i = (s["v(a)"].y - s["v(b)"].y) / 100
    late = y.t > 20e-3
    assert i[late].max() > 1 and i[late].min() < -1
    assert 0.2 < np.mean(abs(i[late]) < 0.02) < 0.8


@pytest.mark.parametrize("part", [p for p in PARTS if p.id.startswith("MOC30")], ids=lambda p: p.id)
def test_mocs(logic_sim, part):
    name, zero = part.value, "zero" in part.info
    milliamps = float(re.search(r"([\d.]+) mA", part.info)[1])
    peak = 0.8 * float(re.search(r"([\d.]+) V", part.info)[1])
    s = run(f"V1 a 0 SINE(0 {peak} 50)\nR1 a b {peak / 32.5e-3}\n"
            f"I1 0 l PULSE(0 {milliamps}m 4m 1u 1u 11m 1)\n"
            f"X1 l 0 b 0 {name}\n.tran 0 40m 0 20u", name)
    t, i = s["v(b)"].t, (s["v(a)"].y - s["v(b)"].y) / (peak / 32.5e-3)
    assert np.interp(3.9e-3, t, i) == pytest.approx(0, abs=1e-4)
    assert (np.interp(6e-3, t, i) < 1e-3) == zero
    assert np.interp(14e-3, t, i) < -25e-3 and abs(np.interp(25e-3, t, i)) < 1e-4


@of("Bridge rectifier")
def test_bridges(logic_sim, part):
    half = part.value.startswith("KBPC")                    # their datasheets state half the current
    amps = part.specs["IF"] * (0.5 if half else 1)
    amps = {"MB6S": 0.4, "GBU4J": 4}.get(part.value, 1 if part.value[0] == "W" else amps)
    s = run(f"I1 0 a {amps}\nX1 a 0 p n {part.value}\nR1 p n 1\n.tran 1u", part.value)
    drop = last(s, "v(a)") - amps
    assert drop == pytest.approx(2 * part.specs["VF"], rel=0.05)


@of("TVS diode", "Bidirectional TVS diode")
def test_tvs(logic_sim, part):
    both = (1, -1) if "Bi" in part.kind else (1,)
    letter = "D1 0 a" if part.kind == "TVS diode" else "X1 0 a"
    for sign in both:
        def volts(amps, sign=sign):
            return sign * last(run(f"I1 0 a {sign * amps}\n{letter} {part.value}\n.tran 1u",
                                   part.value), "v(a)")
        assert volts(1e-3) == pytest.approx(part.specs["VBR"], rel=0.05)
        assert volts(part.specs["IPP"]) == pytest.approx(part.specs["VC"], rel=0.07)
        s = run(f"V1 a 0 {sign * part.specs['VWM']}\n{letter} {part.value}\n.tran 1u", part.value)
        assert abs(last(s, "i(v1)")) < 1e-4


@of("NTC thermistor")
def test_ntc(logic_sim, part):
    for celsius in (0, 25, 85):
        s = run(f"I1 0 a 1u\nX1 a 0 {part.value}\n.temp {celsius}\n.tran 1m", part.value)
        ratio = np.exp(part.specs["B"] * (1 / (celsius + 273.15) - 1 / 298.15))
        assert last(s, "v(a)") * 1e6 == pytest.approx(part.specs["R25"] * ratio, rel=0.01)


VOLTS = {"TC_K": (4.096, 20.644), "TC_J": (5.269, 27.393), "TC_T": (4.279, None),
         "TC_E": (6.319, 37.005), "TC_N": (2.774, 16.748), "TC_S": (0.646, 4.233)}       # NIST, in mV


@of("Thermocouple")
def test_thermocouples(logic_sim, part):
    for celsius, millivolts in zip((100, 500), VOLTS[part.value], strict=True):
        if millivolts:
            s = run(f"X1 a 0 {part.value}\nR1 a 0 1Meg\n*@temperature X1 {celsius}\n.temp 0\n.tran 1m",
                    part.value)
            assert last(s, "v(a)") * 1e3 == pytest.approx(millivolts, abs=2e-3)
    s = run(f"X1 a 0 {part.value}\nR1 a 0 1Meg\n.temp 50\n.tran 1m", part.value)
    assert last(s, "v(a)") == pytest.approx(0, abs=1e-9)            # no difference, no voltage


@pytest.mark.parametrize("name, below", [("TC_K", -3.554), ("TC_J", -4.633), ("TC_T", -3.379)])
def test_thermocouples_in_the_cold(logic_sim, name, below):
    s = run(f"X1 a 0 {name}\nR1 a 0 1G\n*@temperature X1 -100\n.temp 0\n.tran 1m", name)
    assert last(s, "v(a)") * 1e3 == pytest.approx(below, abs=5e-3)


@pytest.mark.parametrize("name, celsius, ohms", [
    ("KTY81_110", 100, 1696), ("KTY81_210", 0, 1630), ("KTY84_130", 100, 1000), ("KTY84_130", 25, 603),
    ("TMP61", 25, 1e4), ("TMP61", 85, 14.6e3), ("PTC", 25, 100), ("PTC", 100, 5400)])
def test_ptc(logic_sim, name, celsius, ohms):
    s = run(f"I1 0 a 1u\nXR1 a 0 {name}\n*@temperature R1 {celsius}\n.tran 1m", name)
    assert last(s, "v(a)") * 1e6 == pytest.approx(ohms, rel=0.02)


@pytest.mark.parametrize("name, cold", [("PT100", 100), ("PT1000", 1000)])
def test_platinum_sensors(logic_sim, name, cold):
    s = run(f"I1 0 a 1u\nX1 a 0 {name}\n.temp 100\n.tran 1m", name)
    assert last(s, "v(a)") * 1e6 == pytest.approx(cold * 1.3851, rel=1e-3)


@of("Varistor")
def test_varistors(logic_sim, part):
    for amps, volts in ((1e-3, "V1mA"), (float(re.search(r"at ([\d.]+) A$", part.info)[1]), "VC")):
        s = run(f"I1 0 a {amps}\nX1 a 0 {part.value}\n.tran 100u", part.value)
        assert last(s, "v(a)") == pytest.approx(part.specs[volts], rel=0.06)


def test_fuse(logic_sim):
    for amps, melts in ((1.4, None), (10, 0.01), (30, 0.01 / 9)):
        end = 3 if melts is None else 4 * melts
        s = run(f"V1 a 0 {amps}\nR1 a b 1\nX1 b 0 FUSE I=1 I2t=1\n.tran 0 {end} 0 {end / 500}", "FUSE")
        i = s["v(a)"].y - s["v(b)"].y
        if melts is None:
            assert i[-1] > 1.2
        else:
            when = s["v(b)"].t[np.argmax(i < amps / 3)]
            assert when == pytest.approx(melts, rel=0.25) and i[-1] < 1e-3


@pytest.mark.parametrize("part", [p for p in PARTS if p.id.startswith("XTAL_")], ids=lambda p: p.id)
def test_crystals(logic_sim, part):
    """These have their series resonance at F, those with a load are in test_crystals.py."""
    f = part.specs["F"]
    s = run(f"V1 a 0 AC 1\nX1 a b {part.value}\nR1 b 0 1k\n.ac lin 2001 {f * 0.9995} {f * 1.0005}",
            part.value)
    assert s["v(b)"].t[np.argmax(abs(s["v(b)"].y))] == pytest.approx(f, rel=4e-5)


@of("Battery")
def test_batteries(logic_sim, part):
    amps = 0.1 * part.specs["Vbat"] / part.specs["Ri"]
    s = run(f"X1 p 0 {part.value}\nI1 p 0 {amps}\n.tran 1u", part.value)
    assert last(s, "v(p)") == pytest.approx(0.9 * part.specs["Vbat"], rel=1e-3)


@of("Relay")
def test_relays(logic_sim, part):
    volts = part.specs["Vcoil"]
    s = run(f"V1 a 0 PULSE(0 {volts} 5m 10u 10u 30m 1)\nV2 c 0 1\nX1 a 0 c nc no {part.value}\n"
            "R1 nc 0 1k\nR2 no 0 1k\n.tran 0 60m 0 50u", part.value)
    closed, opened = s["v(no)"], s["v(nc)"]
    assert np.interp([4e-3, 34e-3, 59e-3], closed.t, closed.y) == pytest.approx([0, 1, 0], abs=0.01)
    assert np.interp([4e-3, 34e-3, 59e-3], opened.t, opened.y) == pytest.approx([1, 0, 1], abs=0.01)
    assert np.max(closed.y + opened.y) < 1.01               # break before make
    # small ones are faster
    least, most = {"REED": (0.5e-3, 3e-3), "TQ2_": (2e-3, 5e-3)}.get(part.id[:4], (5e-3, 15e-3))
    assert least < edge(closed, 0.5, 5e-3) - 5e-3 < most
    s = run(f"V1 a 0 {0.3 * volts}\nV2 c 0 1\nX1 a 0 c nc no {part.value}\nR1 nc 0 1k\nR2 no 0 1k\n"
            ".tran 50m", part.value)
    assert last(s, "v(no)") < 0.01


def test_lamp(logic_sim):
    s = run("V1 a 0 PULSE(0 12 1m 1u 1u 1)\nX1 a 0 LAMP\n.tran 0 0.5 0 0.1m", "LAMP")
    i = -s["i(v1)"].y
    assert i[-1] == pytest.approx(21 / 12, rel=0.02) and i.max() > 8 * i[-1]


def test_light_dependent_resistor(logic_sim):
    r = [last(run(f"I1 0 a 1u\nX1 a 0 LDR Lux={lux}\n.tran 1m", "LDR"), "v(a)") * 1e6
         for lux in (1, 10, 1000)]
    assert r[1] == pytest.approx(10.1e3, rel=0.01) and r[0] > 4 * r[1] > 40 * r[2]


def test_there_is_a_generic_part_for_each_button():
    names = {p.category for p in PARTS}
    assert {"Optocouplers", "Thyristors", "Gate drivers", "Everyday parts"} <= names
