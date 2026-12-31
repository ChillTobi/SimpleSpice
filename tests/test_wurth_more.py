"""Coupled inductors, LEDs and optocouplers of Würth Elektronik, and the generic ones of their types."""

import math
import re

import numpy as np
import pytest
from test_power_parts import edge

from simplespice.library import KINDS, library
from simplespice.simulate import simulate

ALL = list(library().parts.values())
COUPLED = [p for p in ALL if p.kind == "Coupled inductor" and p.specs]
LEDS = [p for p in ALL if p.kind == "LED"]
COLOURS = [p for p in ALL if p.kind.startswith(("RGB LED", "Two-colour LED"))]
OPTOS = [p for p in ALL if p.kind.startswith("Optocoupler") and "base" not in p.kind]
WURTH = [p for p in OPTOS if "Wurth" in p.info]
GROUP = 40


def groups(parts, size=GROUP):
    return [pytest.param(parts[i:i + size], id=str(i)) for i in range(0, len(parts), size)]


def run(lines, parts, commands):
    result = simulate("t\n" + "\n".join(lines) + "\n" + library().models_for({p.value for p in parts})
                      + f"\n{commands}\n.end")
    return {s.name.lower(): s for s in result.signals}


def test_how_many():
    assert len(COUPLED) == 188 and len(WURTH) == 34
    assert sum("Wurth" in p.info for p in LEDS) == 340 and sum("Wurth" in p.info for p in COLOURS) == 50


@pytest.mark.parametrize("parts", groups(COUPLED))
def test_coupled(logic_sim, parts):
    """Inductance, turns, polarity and the leakage inductance with the second winding shorted."""
    free, short = [], []
    for i, p in enumerate(parts):
        free.append(f"I{i} 0 a{i} AC 1\nX{i} a{i} 0 s{i} 0 {p.value}\nR{i} s{i} 0 1G")
        short.append(f"I{i} 0 a{i} AC 1\nX{i} a{i} 0 s{i} 0 {p.value}\nR{i} s{i} 0 1u")
    low = run(free, parts, ".ac lin 1 100 100")
    high = run(short, parts, ".ac lin 1 100k 100k")
    for i, p in enumerate(parts):
        s, w = p.specs, 200 * math.pi
        z = low[f"v(a{i})"].y[0]
        assert abs(z - complex(s["Rdc"], w * s["Lnom"])) < 0.02 * abs(z), p.id
        second = (low[f"v(s{i})"].y[0] / (1j * w * s["Lnom"])).real
        if "Leak" in s:
            coupling = math.sqrt(1 - s["Leak"] / s["Lnom"])
            assert second == pytest.approx(s["Nsec"] * coupling, rel=0.02), p.id
            # where the resistance of the shorted winding does not hide it
            if s["Rdc"] ** 2 / s["Lnom"] < 0.05 * (2e5 * math.pi) ** 2 * s["Leak"] and s["Nsec"] == 1:
                leak = high[f"v(a{i})"].y[0].imag / (2e5 * math.pi)
                assert leak == pytest.approx(s["Leak"], rel=0.1), p.id
        else:
            assert abs(second) < 0.01 and "not coupled" in p.info, p.id


@pytest.mark.parametrize("parts", groups(LEDS))
def test_leds(logic_sim, parts):
    """The voltage at 20 mA, and it falls by about 2 mV/K for each chip."""
    amps = [0.1 if p.id == "TSAL6200" else 0.02 for p in parts]
    lines = [f"I{i} 0 a{i} {amps[i]}\nD{i} a{i} 0 {p.value}" for i, p in enumerate(parts)]
    cold, warm = (run(lines, parts, f".temp {t}\n.tran 1u 10u") for t in (25, 75))
    for i, p in enumerate(parts):
        volts = cold[f"v(a{i})"].y[-1]
        assert volts == pytest.approx(p.specs["VF"], rel=0.02, abs=0.02), p.id
        drift = (warm[f"v(a{i})"].y[-1] - volts) / 50 / max(1, round(volts / 2.9))
        assert -3.3e-3 < drift < -1e-3, p.id


@pytest.mark.parametrize("part", COLOURS, ids=lambda p: p.id)
def test_colours(logic_sim, part):
    """Each LED alone has its voltage, and the others stay dark."""
    pins, specs = KINDS[part.kind].pins, list(part.specs.values())
    anodes, cathodes = ([n for n in pins if n[0] == c] for c in "AK")
    for k, volts in enumerate(specs):
        a, c = anodes[k if len(anodes) > 1 else 0], cathodes[k if len(cathodes) > 1 else 0]
        nodes = " ".join("a" if n == a else "0" if n == c else f"n{n}" for n in pins)
        rest = "\n".join(f"R{n} n{n} 0 1G" for n in pins if n not in (a, c))
        s = run([f"I1 0 a 20m\nX1 {nodes} {part.value}\n{rest}"], [part], ".tran 1u 10u")
        assert s["v(a)"].y[-1] == pytest.approx(volts, abs=0.03)


def opto(part, amps, second=False):
    nodes = {8: "a 0 b 0 c 0 d 0"}.get(len(KINDS[part.kind].pins), "a 0 c 0")
    if second:
        nodes = "b 0 a 0 d 0 c 0"
    return (f"X1 {nodes} {part.value}\nI1 0 a {amps}\nR1 b 0 1G\nR2 d 0 1G")


@pytest.mark.parametrize("part", [p for p in WURTH if p.kind != "Optocoupler"], ids=lambda p: p.id)
def test_ratio(logic_sim, part):
    amps = float(re.search(r"at ([\d.]+) mA", part.info)[1]) / 1e3
    turns = [(1, False)]
    if part.kind == "Optocoupler for AC":
        turns.append((-1, False))
    if part.kind == "Optocoupler, two channels":
        turns.append((1, True))
    for sign, second in turns:
        s = run([opto(part, sign * amps, second), "V1 c 0 5"], [part], ".tran 1m 10m")
        assert -s["i(v1)"].y[-1] / amps * 100 == pytest.approx(part.specs["CTR"], rel=0.12)
        assert s["v(a)"].y[-1] * sign == pytest.approx(1.18, abs=0.12)
    # fully on: a Darlington keeps nearly a volt
    s = run([opto(part, 10e-3), "I2 0 c 2m"], [part], ".tran 1m 10m")
    limits = (0.5, 1.0) if "Darlington" in part.kind else (0.01, 0.4)
    assert limits[0] < s["v(c)"].y[-1] < limits[1]


@pytest.mark.parametrize("name, ratio, amps", [
    ("OPTOAC", 1, 5e-3), ("OPTO2", 1, 5e-3), ("OPTODARL", 20, 1e-3)])
def test_generic_optocouplers(logic_sim, name, ratio, amps):
    part = library().parts[name]
    s = run([opto(part, amps), "V1 c 0 5"], [part], ".tran 1m 10m")
    assert -s["i(v1)"].y[-1] / amps == pytest.approx(ratio, rel=0.05)


def test_optocoupler_on_mains_frequency(logic_sim):
    """The AC type conducts in both half-waves and pauses at the zero crossings."""
    s = run(["V1 m 0 SINE(0 325 50)\nR1 m a 100k\nX1 a 0 c 0 WE_14081424x1x0\nR2 p c 10k\nV2 p 0 5"],
            [library().parts["WE_14081424x1x0"]], ".tran 0 40m 0 20u")["v(c)"]
    at = np.interp([5e-3, 15e-3, 25e-3, 20.02e-3], s.t, s.y)
    assert max(at[:3]) < 0.4 and at[3] > 3


@pytest.mark.parametrize("name, low, high", [
    ("WE_14081714x1x0", 1e-6, 15e-6), ("WE_14181514xxx", 40e-6, 400e-6)])
def test_speed(logic_sim, name, low, high):
    s = run([f"V1 p 0 5\nI1 0 a PULSE(0 10m 10u 10n 10n 1m 1)\nX1 a 0 p e {name}\nR1 e 0 100"],
            [library().parts[name]], ".tran 0 2m 0 1u")["v(e)"]
    top = np.interp(0.9e-3, s.t, s.y)
    rise = edge(s, 0.9 * top, 10e-6) - edge(s, 0.1 * top, 10e-6)
    assert low < rise < high


def test_sepic(logic_sim):
    """A SEPIC converter with one coupled inductor: 5 V from 12 V at a duty cycle of about 0.3."""
    part = library().parts["WE_7448709220"] if "WE_7448709220" in library().parts else COUPLED[40]
    s = run([f"V1 in 0 12\nX1 in sw 0 out2 {part.value}\nC1 sw out2 10u IC=12\nS1 sw 0 g 0 SW\nV2 g 0 "
             "PULSE(0 5 0 10n 10n 1u 3u)\nD1 out2 out DS\nC2 out 0 47u IC=5\nR1 out 0 10\n"
             ".model SW SW(Ron=20m Roff=1Meg Vt=2.5)\n.model DS D(Is=1u N=1 Rs=20m)"],
            [part], ".tran 0 1.5m 0 50n uic")["v(out)"]
    assert np.mean(s.y[s.t > 1.2e-3]) == pytest.approx(5.4, abs=0.8)
