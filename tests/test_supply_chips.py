"""Comparators, amplifiers, converters and optocouplers keep the values of their datasheets."""

import re
from pathlib import Path

import numpy as np
import pytest
from test_library import last, run

import simplespice.library
from simplespice.library import library

P = library().parts
LIB = (Path(simplespice.library.__file__).parent / "supply_chips.lib").read_text(encoding="utf-8")
NEW = [P[n] for n in re.findall(r"^\.subckt (\S+)", LIB, re.M)]


def of(*kinds):
    return pytest.mark.parametrize("part", [p for p in NEW if p.kind in kinds], ids=lambda p: p.id)


def number(text, pattern):
    return float(re.search(pattern, text)[1])


@of("Comparator")
def test_comparator(logic_sim, part):
    """Its delay, its two levels, and which of them need a pull-up resistor."""
    value, unit = re.search(r"Comparator, ([\d.]+) (ns|us)", part.info).groups()
    delay = float(value) * {"ns": 1e-9, "us": 1e-6}[unit]
    volts = min(5, part.specs["Vmax"])
    pull = "open output" in part.info
    edge = delay / 50
    s = run(f"V1 v 0 {volts}\nV2 n 0 1\nV3 p 0 PULSE(0.9 1.1 {2 * delay} {edge} {edge} {10 * delay} 1)\n"
            f"R1 v out {'2.2k' if pull else '1Meg'}\nX1 p n v 0 out {part.value}\n"
            f".tran 0 {24 * delay} 0 {delay / 40}", part.value)["v(out)"]
    before, high, after = np.interp([1.9 * delay, 11 * delay, 23.5 * delay], s.t, s.y)
    assert before < 0.35 and after < 0.35 and high > 0.95 * volts
    falling = s.t[(s.t > 12 * delay) & (s.y < volts / 2)][0] - 12 * delay
    assert 0.6 * delay < falling < 1.6 * delay
    if not pull:
        rising = s.t[(s.t > 2 * delay) & (s.y > volts / 2)][0] - 2 * delay
        assert 0.6 * delay < rising < 1.6 * delay
    else:
        s = run(f"V1 v 0 {volts}\nV2 n 0 1\nV3 p 0 1.1\nR1 out 0 1Meg\nX1 p n v 0 out {part.value}\n"
                f".tran {5 * delay}", part.value)
        assert last(s, "v(out)") < 0.1                      # nothing pulls it up


@of("Current-sense amplifier", "Current-sense amplifier with one reference",
    "Current-sense amplifier with reference")
def test_current_sense_amplifier(logic_sim, part):
    supply = 5.0
    pins = {"Current-sense amplifier": "", "Current-sense amplifier with one reference": " r",
            "Current-sense amplifier with reference": " r r"}[part.kind]
    gain = part.specs.get("Gain", 2)                        # INA138 and INA168: with 10k to GND
    load = "" if "Gain" in part.specs else "RL out 0 10k\n"
    rest = 1.0 if pins else 0.0
    lines = (f"V1 v 0 {supply}\nVr r 0 {rest}\nVc n 0 12\nV2 p n {1.5 / gain} AC 1\n{load}"
             f"X1 p n v 0{pins} out {part.value}\n")
    s = run(lines + ".tran 10u", part.value)
    assert last(s, "v(out)") == pytest.approx(rest + 1.5, rel=0.01)
    if "Gain" in part.specs:
        s = run(lines + ".ac dec 40 10 100Meg", part.value)["v(out)"]
        size = np.abs(s.y)
        assert size[0] == pytest.approx(gain, rel=0.01)
        assert s.t[size < gain * 0.7071][0] == pytest.approx(part.specs["BW"], rel=0.12)


@of("Instrumentation amplifier")
def test_instrumentation_amplifier(logic_sim, part):
    half = min(15.0, part.specs["Vmax"] / 2)
    supply = f"V1 v 0 {half}\nV2 e 0 {-half}\n"

    def measure(circuit):
        s = run(f"{supply}{circuit}.ac dec 40 1 200Meg", part.value)["v(out)"]
        size = np.abs(s.y)
        return size[0], s.t[size < size[0] * 0.7071][0]
    if part.symbol == "diffamp":
        gain = 10 if "10 times" in part.info else 0.5 if "half" in part.info else 1
        found, band = measure(f"V3 p 0 0 AC 1\nX1 p 0 v e out 0 out {part.value}\n")
        assert found == pytest.approx(gain, rel=0.01)
        assert band == pytest.approx(part.specs["BW"], rel=0.25)
        s = run(f"{supply}V3 p 0 0 AC 1\nX1 p p v e out 0 out {part.value}\n.ac dec 5 1 100", part.value)
        assert abs(s["v(out)"].y[0]) < 1e-3                 # the same voltage at both: nothing
        return
    least, ohms = re.search(r"Gain = ([\d.]+) \+ ([\d.]+)k/RG", part.info).groups()
    least, ohms = float(least), float(ohms) * 1e3
    found, band = measure(f"V3 p 0 0 AC 1\nX1 p 0 a b v e out 0 {part.value}\n")
    assert found == pytest.approx(least, rel=0.01)
    assert band == pytest.approx(part.specs["BW"], rel=0.3)
    found, band = measure(f"V3 p 0 0 AC 1\nRg a b {ohms / (100 - least)}\n"
                          f"X1 p 0 a b v e out 0 {part.value}\n")
    assert found == pytest.approx(100, rel=0.01)
    value, unit = re.search(r"([\d.]+) (kHz|MHz) at 100", part.info).groups()
    assert band == pytest.approx(float(value) * {"kHz": 1e3, "MHz": 1e6}[unit], rel=0.3)


@of("Step-up converter")
def test_step_up(logic_sim, part):
    """Three times the input voltage at a fifth of the largest possible current."""
    specs = part.specs
    f = {"MHz": 1e6, "kHz": 1e3}
    value, unit = re.search(r"in, ([\d.]+) (kHz|MHz)", part.info).groups()
    f = float(value) * f[unit]
    least = number(part.info, r"converter, ([\d.]+) V")
    entry = max(3.3, least + 0.5)
    volts = 9.0
    amps = 0.2 * specs["Isw"] * entry / volts
    coil = entry / (0.35 * specs["Isw"] * f) * 0.6
    smooth = max(20 * amps / (f * 0.09), 2.2e-6)
    end = 600 / f
    s = run(f"V1 in 0 {entry}\nL1 in sw {coil} Rser=20m\nX1 in sw 0 fb in {part.value}\n"
            f"D1 sw out SB560\nC1 out 0 {smooth} Rser=5m\nR1 out fb {volts / specs['Vout'] - 1}k\n"
            f"R2 fb 0 1k\nRl out 0 {volts / amps}\n.tran {end}", part.value, "SB560")["v(out)"]
    late = s.t > 0.85 * end
    assert np.trapezoid(s.y[late], s.t[late]) / np.ptp(s.t[late]) == pytest.approx(volts, rel=0.03)
    assert np.ptp(s.y[late]) < 0.05 * volts


@pytest.mark.parametrize("name, on", [("LM2599_5V", "in"), ("LM2676_5V", "in"), ("LM2594_5V", "0"),
                                      ("TPS563201", "in"), ("TPS62260", "in")])
def test_step_down_switched_off(logic_sim, name, on):
    entry = min(12, P[name].specs["Vinmax"] - 1)
    off = "0" if on == "in" else "in"
    s = run(f"V1 in 0 {entry}\nX1 in sw 0 fb {off} {name}\nD1 0 sw SB560\nL1 sw out 33u\nR1 out fb 1m\n"
            "C1 out 0 47u\nRl out 0 10\n.tran 0.3m", name, "SB560")
    assert abs(last(s, "v(out)")) < 0.05


@pytest.mark.parametrize("name, amps", [("DRV8231", 1), ("DRV8251", 1)])
def test_motor_driver(logic_sim, name, amps):
    ohm = number(P[name].info, r"([\d.]+) Ω")
    for a, b, sign in ((5, 0, 1), (0, 5, -1), (5, 5, 0)):
        s = run(f"V1 v 0 12\nV2 a 0 {a}\nV3 b 0 {b}\nX1 v a b r 0 0 x y {name}\nV4 r 0 3\n"
                f"Rm x y {12 / amps}\n.tran 20u", name)
        assert last(s, "v(x)") - last(s, "v(y)") == pytest.approx(
            sign * 12 / (1 + ohm * amps / 12), abs=0.15)
