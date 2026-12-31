"""LTC gate drivers, ADG switches and TimerBlox."""

import re

import numpy as np
import pytest

from simplespice.library import library, symbols
from simplespice.simulate import simulate

PARTS = library().parts
SWITCH = {p.id: float(re.search(r"([\d.]+) Ω", p.info)[1]) for p in PARTS.values()
          if p.family.startswith("adg")}
SPEED = {key: float(re.search(r"([\d.]+) ns", PARTS[key].info)[1]) * 1e-9 for key in SWITCH}


def run(net, *models):
    result = simulate(f"t\n{net}\n{library().models_for(list(models))}\n.end")
    return {s.name.lower(): s for s in result.signals}


def edges(signal, level, rising=True):
    high = signal.y > level
    at = np.flatnonzero(high[1:] != high[:-1])
    return [float(np.interp(level, *sorted_pair(signal, k))) for k in at if high[k + 1] == rising]


def sorted_pair(signal, k):
    y, t = signal.y[k:k + 2], signal.t[k:k + 2]
    return (y, t) if y[0] < y[1] else (y[::-1], t[::-1])


def value(signal, time):
    return float(np.interp(time, signal.t, signal.y))


# ---- gate drivers

@pytest.mark.parametrize("key", [k for k, p in PARTS.items() if p.symbol == "hsdrv"])
def test_high_side_driver(logic_sim, key):
    s = run(f"V1 v 0 10\nV2 in 0 PULSE(0 5 5u 1n 1n 5u 20u)\nV3 p 0 40\nX1 in v 0 b g s {key}\n"
            f"D1 v b DB\n"
            f".model DB D(Is=1e-9)\nC1 b s 0.1u\nM1 p g s s IRF540N\nR1 s 0 20\n"
            f".tran 0 50u", key, "IRF540N")
    assert value(s["v(s)"], 8e-6) > 39 and value(s["v(s)"], 15e-6) < 0.5
    assert value(s["v(s)"], 28e-6) > 39


def test_ltc7001_stays_on(logic_sim):
    """Without its charge pump the LTC4440 loses the gate voltage."""
    left = {}
    for key in ("LTC7001", "LTC4440"):
        s = run(f"V1 v 0 10\nV2 in 0 PULSE(0 5 1m 1n 1n 1 2)\nV3 p 0 40\nX1 in v 0 b g s {key}\n"
                f"D1 v b DB\n"
                f".model DB D(Is=1e-9)\nC1 b s 0.1u\nM1 p g s s IRF540N\nR1 s 0 20\n"
                f".tran 0 30m", key, "IRF540N")
        left[key] = (s["v(g)"].y - s["v(s)"].y)[s["v(g)"].t > 1.1e-3].min()
    assert left["LTC7001"] > 9 and left["LTC4440"] < 5


HALF = ("V1 v 0 {v}\nV3 p 0 24\nD1 v b DB\n.model DB D(Is=1e-9)\nC1 b s 0.22u\nM1 p g s s IRF540N\n"
        "M2 s l 0 0 IRF540N\nR1 s 0 50\n")


@pytest.mark.parametrize("key, volts", [("LTC4449", 6), ("LTC4442", 8)])
def test_driver_with_one_input(logic_sim, key, volts):
    s = run(HALF.format(v=volts) + "V2 x 0 PULSE(0 3.3 5u 2n 2n 5u 10u)\nV4 vl 0 3.3\n"
                                   "V5 en 0 PULSE(5 0 22u 1n 1n 1 2)\n"
            "S1 x in en 0 SX\n.model SX SW(Ron=10 Roff=1G Vt=2.5 Vh=0)\n"
            f"X1 in vl v 0 b g s l {key}\n.tran 0 40u", key, "IRF540N")
    assert value(s["v(s)"], 18e-6) > 23 and value(s["v(s)"], 13e-6) < 0.5
    gate = s["v(g)"].y - s["v(s)"].y                        # never both on
    assert not np.any((gate > 3) & (s["v(l)"].y > 3))
    assert value(s["v(l)"], 35e-6) < 0.5 and value(s["v(s)"], 35e-6) < 0.5     # open: both off


def test_half_bridge_drivers_with_both_inputs_high(logic_sim):
    both = {}
    for key in ("LTC4444", "LTC4446"):
        s = run("V1 v 0 10\nV2 b 0 10\nV3 h 0 PULSE(0 5 2u 1n 1n 1 2)\nV4 l 0 PULSE(0 5 1u 1n 1n 1 2)\n"
                f"X1 h l v 0 b ho 0 lo {key}\nC1 ho 0 1n\nC2 lo 0 1n\n.tran 0 5u", key)
        both[key] = value(s["v(ho)"], 4e-6) > 9 and value(s["v(lo)"], 4e-6) > 9
    assert both == {"LTC4444": False, "LTC4446": True}


def test_ltc4441_makes_its_gate_voltage(logic_sim):
    s = run("V1 vin 0 12\nX1 in en vin 0 fb d g LTC4441\nR1 d fb 330k\nR2 fb 0 100k\nC1 d 0 10u\n"
            "C2 g 0 10n\n"
            "V2 in 0 PULSE(0 5 5m 1n 1n 10u 20u)\n.tran 0 5.1m 0 1u", "LTC4441")
    assert value(s["v(d)"], 4.9e-3) == pytest.approx(1.21 * 4.3, rel=0.02)
    late = s["v(g)"].y[s["v(g)"].t > 5.02e-3]
    assert late.max() == pytest.approx(5.2, rel=0.03) and late.min() < 0.05


# ---- switches

def supplies(part):
    """The voltages, and the largest ones that the text gives as an example."""
    low, high = (float(v) for v in part.supply.split()[2:])
    split = re.search(r"±([\d.]+) V", part.info)
    volts = float(split[1]) if split else min(5, 3 if high < 4 else 5)
    return volts, -volts if split else 0


@pytest.mark.parametrize("key", [k for k in SWITCH if PARTS[k].symbol in ("tmux6111", "lvc1g66")])
def test_analog_switch(logic_sim, key):
    part, (top, bottom) = PARTS[key], supplies(PARTS[key])
    pins = "a b c v n 0" if part.symbol == "tmux6111" else "a b c v 0"
    s = run(f"V1 v 0 {top}\nV2 n 0 {bottom}\nV3 a 0 1\nV4 c 0 PULSE(0 3 1u 1n 1n 2u 9u)\n"
            f"X1 {pins} {key}\n"
            f"R1 b 0 {20 * SWITCH[key]}\n.tran 0 5u", key)
    on, off = (0.9e-6, 2.9e-6) if "is low" in part.info else (2.9e-6, 0.9e-6)
    assert value(s["v(b)"], off) < 1e-3
    assert 20 * (1 / value(s["v(b)"], on) - 1) == pytest.approx(1, rel=0.12)
    change = edges(s["v(b)"], 0.5, on > off)[0] - 1e-6
    assert change == pytest.approx(SPEED[key], rel=0.3, abs=6e-9)


@pytest.mark.parametrize("key", [k for k in SWITCH if PARTS[k].symbol in ("adgspdt", "ts5a3159")])
def test_analog_changeover_switch(logic_sim, key):
    part, (top, bottom) = PARTS[key], supplies(PARTS[key])
    # a is joined while c is low
    pins = "d a b c v n 0" if part.symbol == "adgspdt" else "d b a c v 0"
    s = run(f"V1 v 0 {top}\nV2 n 0 {bottom}\nV3 a 0 1\nV5 b 0 2\nV4 c 0 PULSE(0 2.8 1u 1n 1n 2u 9u)\n"
            f"X1 {pins} {key}\nR1 d 0 {20 * SWITCH[key]}\n.tran 0 5u", key)
    for time, volts in ((0.9e-6, 1), (2.9e-6, 2), (4.8e-6, 1)):
        assert 20 * (volts / value(s["v(d)"], time) - 1) == pytest.approx(1, rel=0.12)
    # it breaks before it makes: b is never joined to a, only the charge of D goes there
    assert s["i(v3)"].y.max() < 0.1 / (2 * SWITCH[key])


@pytest.mark.parametrize("key", [k for k in SWITCH if "multiplexer" in PARTS[k].info])
def test_analog_multiplexer(logic_sim, key):
    part, (top, bottom) = PARTS[key], supplies(PARTS[key])
    names = [pin.name for pin in sorted(symbols().get(part.symbol).pins, key=lambda pin: pin.order)]
    channels = max(int(m[1]) for n in names if (m := re.fullmatch(r"S(\d+)[AB]?", n)))
    bits, step = [2, 3, 4][[4, 8, 16].index(channels)], 2e-6
    net = [f"V1 vdd 0 {top}", f"V2 vss 0 {bottom}",
           f"V3 en 0 PULSE(2.8 0 {channels * step} 1n 1n 1 2)"]
    net += [f"Va{k} a{k} 0 PULSE(0 2.8 {step * 2**k} 1n 1n {step * 2**k - 1e-9} {step * 2**(k + 1)})"
            for k in range(bits)]
    for n in names:
        if m := re.fullmatch(r"S(\d+)([AB]?)", n):
            net.append(f"V{n} {n} 0 {(int(m[1]) + 0.5 * (m[2] == 'B')) * 0.1}")
    outputs = [n for n in names if n in ("D", "DA", "DB")]
    net += [f"R{n} {n} 0 1k" for n in outputs]
    nodes = " ".join("0" if n == "GND" else n for n in names)
    s = run("\n".join(net) + f"\nX1 {nodes} {key}\n.tran 0 {(channels + 1) * step}", key)
    for n in outputs:
        for c in range(channels):
            volts = (c + 1 + 0.5 * (n == "DB")) * 0.1
            got = value(s[f"v({n.lower()})"], (c + 0.9) * step)
            assert got == pytest.approx(volts * 1e3 / (1e3 + SWITCH[key]), rel=5e-3)
        assert abs(value(s[f"v({n.lower()})"], (channels + 0.9) * step)) < 1e-3


# ---- TimerBlox

def timer(key, code, ohms, stop, extra="V2 inp 0 0", volts=5):
    s = run(f"V1 v 0 {volts}\n{extra}\nR1 set 0 {ohms}\nV3 div 0 {(code + 0.5) / 16 * volts}\n"
            f"X1 inp 0 set div v out {key}\nR2 out 0 100k\n.tran 0 {stop} 0 {stop / 200}", key)
    return s["v(out)"]


@pytest.mark.parametrize("code, divider", [(0, 1), (3, 8), (7, 128), (8, 128), (15, 1)])
@pytest.mark.parametrize("ohms", [50e3, 200e3])
def test_ltc6990_frequency(logic_sim, code, divider, ohms):
    period = 1e-6 * divider * ohms / 50e3
    out = timer("LTC6990", code, ohms, 6 * period, "V2 inp 0 5")
    assert np.mean(np.diff(edges(out, 2.5))) == pytest.approx(period, rel=0.01)
    assert timer("LTC6990", code, ohms, 3 * period).y.max() < 0.1              # OE low


@pytest.mark.parametrize("key, wait", [("LTC6991", 0), ("LTC6995_1", 0), ("LTC6995_2", 5)])
@pytest.mark.parametrize("code, divider", [(0, 1), (2, 64), (7, 2**21)])
def test_slow_oscillators(logic_sim, key, wait, code, divider):
    period = 1.024e-3 * divider * 2
    out = timer(key, code, 100e3, 4 * period, f"V2 inp 0 {wait}")
    up = edges(out, 2.5)
    assert up[0] == pytest.approx(period / 2, rel=0.02)
    assert np.mean(np.diff(up)) == pytest.approx(period, rel=0.01)
    assert timer(key, code, 100e3, period * 2, f"V2 inp 0 {5 - wait}").y.max() < 0.1


@pytest.mark.parametrize("key, low, high", [("LTC6992_1", 0, 1), ("LTC6992_2", 0.05, 0.95),
                                            ("LTC6992_3", 0, 0.95), ("LTC6992_4", 0.05, 1)])
@pytest.mark.parametrize("mod", [0, 0.3, 0.5, 0.8, 1])
@pytest.mark.parametrize("code, divider", [(0, 1), (2, 16), (13, 16)])
def test_ltc6992_duty_cycle(logic_sim, key, low, high, mod, code, divider):
    duty, period = min(max((mod - 0.1) / 0.8, low), high), 1e-6 * divider * 4
    out = timer(key, code, 200e3, 8 * period, f"V2 inp 0 {mod}")
    part = (out.t > period) & (out.t < 7 * period)
    mean = np.trapezoid(out.y[part], out.t[part]) / np.ptp(out.t[part]) / 5
    assert mean == pytest.approx(1 - duty if code > 7 else duty, abs=0.012)
    if 0 < duty < 1:
        assert np.mean(np.diff(edges(out, 2.5))) == pytest.approx(period, rel=0.01)


@pytest.mark.parametrize("number", [1, 2, 3, 4])
@pytest.mark.parametrize("code, divider", [(0, 1), (3, 512), (14, 8)])
def test_ltc6993_pulse(logic_sim, number, code, divider):
    time = 1e-6 * divider * 2
    # two pulses at the input, the second during the pulse at the output
    out = timer(f"LTC6993_{number}", code, 100e3, 5 * time,
                f"V2 inp 0 PULSE(0 5 {time} 1n 1n {time / 4} {time / 2} 2)")
    rising, inverted = number < 3, code > 7
    first = time if rising else 1.25 * time
    start, end = edges(out, 2.5, not inverted), edges(out, 2.5, inverted)
    assert start == [pytest.approx(first, abs=3e-8)]
    again = number in (2, 4)
    assert end[-1] - first == pytest.approx(time * (1.5 if again else 1), rel=0.02, abs=2e-8)


@pytest.mark.parametrize("key", ["LTC6994_1", "LTC6994_2"])
@pytest.mark.parametrize("code, divider", [(0, 1), (3, 512), (14, 8)])
def test_ltc6994_delay(logic_sim, key, code, divider):
    time, second = 1e-6 * divider * 2, code > 7
    out = timer(key, code, 100e3, 9 * time,
                f"V2 inp 0 PWL(0 0 {time} 0 {time + 1e-9} 5 {4 * time} 5 {4 * time + 1e-9} 0 "
                f"{7 * time} 0 {7 * time + 1e-9} 5 {7.5 * time} 5 {7.5 * time + 1e-9} 0)")
    near = dict(rel=0.02, abs=4e-8)
    if key == "LTC6994_2":
        assert edges(out, 2.5, not second) == [pytest.approx(2 * time, **near)]
        assert edges(out, 2.5, second) == [pytest.approx(5 * time, **near)]
    elif not second:
        assert edges(out, 2.5) == [pytest.approx(2 * time, **near)]
        assert edges(out, 2.5, False) == [pytest.approx(4 * time, **near)]
    else:
        assert edges(out, 2.5)[-1] == pytest.approx(7 * time, **near)
        assert edges(out, 2.5, False)[1] == pytest.approx(5 * time, **near)
