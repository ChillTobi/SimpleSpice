"""Power op-amps, analog and load switches, reset chips and isolators."""

from dataclasses import replace

import numpy as np
import pytest
from test_chips import at, crossings
from test_library import run


def falls(signal, level):
    """Times when the signal goes down through a level."""
    return crossings(replace(signal, y=-signal.y), -level)


@pytest.mark.parametrize("name, volts, load, rate, top", [
    ("LM3886", 28, 8, 19e6, 26), ("LM1875", 25, 8, 8e6, 20.6), ("LM675", 25, 8, 8e6, 20.6),
    ("OPA548", 30, 8, 10e6, 25.5), ("OPA177", 15, 2e3, .3e6, 13.4), ("LF356", 15, 2e3, 12e6, 12.5),
    ("TLV9001", 2.5, 10e3, 2e6, 2.47)])
def test_op_amp(logic_sim, name, volts, load, rate, top):
    """A gain of 10 with its slew rate, and the largest output voltage."""
    size = volts / 40
    end = max(100 * size * 2 / rate, 60 / rate * volts / 15)
    s = run(f"V1 p 0 {volts}\nV2 n 0 -{volts}\nV3 i 0 PWL(0 0 {end} 0 {end * 1.001} {volts / 5})\n"
            f"X1 i m p n out {name}\nR1 out m 9k\nR2 m 0 1k\nRl out 0 {load}\n.tran {4 * end}", name)
    out = s["v(out)"]
    assert at(out, 0.9 * end) == pytest.approx(0, abs=0.02)
    assert at(out, 3.9 * end) == pytest.approx(top, rel=0.05)
    steps = np.diff(np.interp(np.linspace(end, 2 * end, 400), out.t, out.y)) / (end / 399)
    assert 0.6 * rate < steps.max() < 1.05 * rate


@pytest.mark.parametrize("name, gain", [
    ("INA210", 200), ("INA211", 500), ("INA212", 1000), ("INA213", 50), ("INA214", 100),
    ("INA215", 75)])
def test_sense_amplifier_with_reference(logic_sim, name, gain):
    s = run(f"V1 v 0 5\nVr r 0 2.5\nVc c 0 12\nVs a c {{1/{gain}}}\nX1 a c v 0 r out {name}\n"
            f"X2 c a v 0 r o2 {name}\n"
            ".tran 2m".replace(f"{{1/{gain}}}", str(1 / gain)), name)
    assert at(s["v(out)"], 2e-3) == pytest.approx(3.5, abs=0.01)
    assert at(s["v(o2)"], 2e-3) == pytest.approx(1.5, abs=0.01)


@pytest.mark.parametrize("name", ["INA139", "INA169"])
def test_sense_amplifier_with_current_output(logic_sim, name):
    s = run(f"V1 v 0 5\nVc c 0 24\nVs a c PWL(0 0.1 0.1m 0.1 0.11m 1)\nX1 a c v 0 out {name}\n"
            "R1 out 0 20k\n.tran 0.3m",
            name)
    assert at(s["v(out)"], 0.09e-3) == pytest.approx(2, abs=0.01)
    assert at(s["v(out)"], 0.29e-3) == pytest.approx(4.1, abs=0.1)


def test_ts5a3159(logic_sim):
    s = run("V1 v 0 5\nVa a 0 1\nVb b 0 4\nVi i 0 PULSE(0 3.3 100n 1n 1n 200n)\n"
            "X1 c a b i v 0 TS5A3159\nR1 c 0 50\n"
            ".tran 0.5u", "TS5A3159")
    assert at(s["v(c)"], 90e-9) == pytest.approx(4 * 50 / 50.75, abs=0.03)
    assert at(s["v(c)"], 290e-9) == pytest.approx(50 / 50.75, abs=0.02)
    between = (s["v(c)"].t > 100e-9) & (s["v(c)"].t < 200e-9)
    assert s["v(c)"].y[between].min() < 0.9     # both open


def test_tmux1108(logic_sim):
    inputs = " ".join(f"s{k}" for k in range(8))
    volts = "\n".join(f"V{k} s{k} 0 {0.5 * k + 0.5}" for k in range(8))
    bits = "\n".join(f"Va{k} a{k} 0 PULSE(0 3.3 {2**k}u 1n 1n {2**k}u {2**(k + 1)}u)" for k in range(3))
    s = run(f"Vv v 0 5\n{volts}\n{bits}\nVe e 0 PULSE(3.3 0 8.5u 1n 1n 9u)\n"
            f"X1 {inputs} d a0 a1 a2 e v 0 TMUX1108\n"
            "R1 d 0 200\n.tran 10u", "TMUX1108")
    for k in range(8):
        assert at(s["v(d)"], (k + 0.5) * 1e-6) == pytest.approx((0.5 * k + 0.5) * 200 / 202.5, rel=0.01)
    assert at(s["v(d)"], 9.5e-6) < 0.001


def test_tps22918(logic_sim):
    """1 nF: 2.5 ms from 10 % to 90 % of 5 V, and QOD empties the output."""
    s = run("V1 v 0 5\nVo o 0 PULSE(0 3.3 0.1m 1u 1u 6m)\nX1 v 0 o ct out out TPS22918\nCt ct 0 1n\n"
            "C1 out 0 10u\n"
            "R1 out 0 10\n.tran 9m", "TPS22918")
    out = s["v(out)"]
    low, high = (crossings(out, level)[0] for level in (0.5, 4.5))
    assert high - low == pytest.approx(2.54e-3, rel=0.1)
    assert low - 0.1e-3 == pytest.approx(0.69e-3, rel=0.15)
    assert at(out, 6e-3) == pytest.approx(5 - 0.5 * 0.052, abs=0.01)
    assert at(out, 8.9e-3) < 0.01


def test_lm66100(logic_sim):
    """Two of them choose the higher supply."""
    s = run("V1 a 0 5\nV2 b 0 PWL(0 3.3 0.5m 3.3 0.6m 5.5 1m 5.5)\nX1 a 0 b s1 out LM66100\n"
            "X2 b 0 a s2 out LM66100\n"
            "R1 out 0 100\nC1 out 0 1u\nR2 s1 out 10k\n.tran 1m", "LM66100")
    assert at(s["v(out)"], 0.45e-3) == pytest.approx(5 - 0.05 * 0.079, abs=0.004)
    assert at(s["v(out)"], 0.95e-3) == pytest.approx(5.5 - 0.055 * 0.076, abs=0.004)
    assert at(s["v(s1)"], 0.45e-3) > 4.9 and at(s["v(s1)"], 0.95e-3) < 0.1


@pytest.mark.parametrize("resistor, limit", [(20, 1.283), (49.9, 0.525)])
def test_tps2553(logic_sim, resistor, limit):
    s = run(f"V1 v 0 5\nVe e 0 PULSE(0 5 0.1m 1u 1u 1)\nX1 v 0 e f il out TPS2553\n"
            f"R1 il 0 {resistor}k\nRf f v 10k\n"
            "Rl out 0 50\nS1 out x s 0 SW\nR2 x 0 0.5\nVs s 0 PULSE(0 1 4m 1u 1u 1)\n"
            ".model SW SW(Ron=1m Roff=1G Vt=0.5)\n"
            "C1 out 0 1u\n.tran 14m", "TPS2553")
    assert at(s["v(out)"], 3.9e-3) == pytest.approx(5 - 0.1 * 0.085, abs=0.005)
    assert at(s["v(out)"], 13e-3) == pytest.approx(limit * 0.495, rel=0.03)
    assert at(s["v(f)"], 10e-3) > 4.9 and at(s["v(f)"], 13e-3) < 0.1


@pytest.mark.parametrize("name, level", [
    ("TLV803Z", 2.25), ("TLV803R", 2.64), ("TLV803S", 2.93), ("TLV803M", 4.38),
    ("TPS3809J25", 2.25), ("TPS3809L30", 2.64), ("TPS3809K33", 2.93), ("TPS3809I50", 4.55),
    ("TPS3839G18", 1.67), ("TPS3839L30", 2.63), ("TPS3839K33", 2.93), ("TPS3839K50", 4.38),
    ("TPS3823_25", 2.25), ("TPS3823_30", 2.63), ("TPS3823_33", 2.93), ("TPS3823_50", 4.55)])
def test_reset_chip(logic_sim, name, level):
    pins = "r 0 m w v" if "3823" in name else "0 r v"
    s = run(f"V1 v 0 PWL(0 0 1m 5 10m 5 11m 0)\nX1 {pins} {name} Tdel=2m\nR1 v r 10k\nR2 m 0 1G\n"
            "R3 w 0 1G\n.tran 12m", name)
    rise, fall = crossings(s["v(r)"], level - 0.1)[-1], falls(s["v(r)"], level - 0.1)[-1]
    assert at(s["v(r)"], 2e-3) < 0.1
    assert rise == pytest.approx(level / 5 * 1e-3 + 2e-3, abs=0.05e-3)
    assert at(s["v(r)"], 9e-3) > 4.9
    assert at(s["v(v)"], fall) == pytest.approx(level, abs=0.06)


def test_watchdog(logic_sim):
    s = run("V1 v 0 5\nVw w 0 PULSE(0 5 0 1u 1u 0.5m 1m 6)\nVm m 0 PULSE(5 0 14m 1u 1u 0.1m)\n"
            "X1 r 0 m w v TPS3823_50 Tdel=2m Tdog=3m\n.tran 20m", "TPS3823_50")
    r = s["v(r)"]
    assert at(r, 3e-3) > 4.9 and at(r, 7.5e-3) > 4.9          # edges in time
    assert at(r, 9.5e-3) < 0.1 and at(r, 11.5e-3) > 4.9       # the last edge was at 5.5 ms
    assert at(r, 14.05e-3) < 0.1 and at(r, 15.5e-3) < 0.1     # MR
    assert at(r, 17e-3) > 4.9


@pytest.mark.parametrize("name, level", [
    ("TL7702A", 2.53), ("TL7705A", 4.55), ("TL7709A", 7.6), ("TL7712A", 10.8), ("TL7715A", 13.5)])
def test_tl7705(logic_sim, name, level):
    s = run(f"V1 v 0 18\nVs s 0 PWL(0 0 1m {level * 1.1} 5m {level * 1.1} 6m 0)\n"
            f"X1 ref ri ct 0 n r s v {name}\n"
            "C1 ct 0 0.1u\nC2 ref 0 0.1u\nR1 v n 10k\nR2 r 0 10k\n.tran 7m", name)
    rise, fall = crossings(s["v(n)"], 9)[-1], falls(s["v(n)"], 9)[-1]
    assert rise - 1e-3 / 1.1 == pytest.approx(1.3e-3, rel=0.1)
    assert at(s["v(s)"], fall) == pytest.approx(level, rel=0.02)
    assert at(s["v(r)"], 1.5e-3) > 15 and at(s["v(r)"], 4e-3) < 0.1
    assert at(s["v(ref)"], 4e-3) == pytest.approx(2.53, abs=0.01)


@pytest.mark.parametrize("name", ["ISO7720", "ISO7721"])
def test_isolator(logic_sim, name):
    """The other side is 100 V higher."""
    back = name == "ISO7721"
    pins = "v1 0 a o2 v2 g oa b" if back else "v1 0 a a v2 g oa o2"
    s = run(f"V1 v1 0 PWL(0 3.3 1u 3.3 1.1u 0)\nVg g 0 100\nV2 v2 g 5\n"
            "Va a 0 PULSE(0 3.3 100n 1n 1n 300n)\n"
            f"Vb b g PULSE(0 5 100n 1n 1n 300n)\nX1 {pins} {name}\n.tran 1.5u", name)
    edges = [crossings(s["v(oa)"], 102.5)[-2], falls(s["v(oa)"], 102.5)[-1]]
    assert np.array(edges) - [100e-9, 401e-9] == pytest.approx(11e-9, abs=2.5e-9)
    assert at(s["v(oa)"], 300e-9) == pytest.approx(105, abs=0.05)
    assert at(s["v(oa)"], 700e-9) == pytest.approx(100, abs=0.05)
    assert at(s["v(oa)"], 1.4e-6) == pytest.approx(105, abs=0.05)          # no supply on the other side
    assert at(s["v(o2)"], 300e-9) == pytest.approx(3.3 if back else 105, abs=0.05)
