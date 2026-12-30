"""Resettable fuses, stepper drivers and optocouplers for gates."""
import re

import numpy as np
import pytest
from test_library import last, run

from simplespice.library import library


def named(*ids):
    parts = [p for p in library().parts.values() if p.id.startswith(ids)]
    assert len(parts) >= len(ids)
    return pytest.mark.parametrize("part", parts, ids=lambda p: p.id)


@named("MF_R")
def test_resettable_fuse(logic_sim, part):
    hold = float(re.search(r"lets ([\d.]+) A", part.info)[1])
    for factor, trips in ((1, False), (4, True)):
        s = run(f"V1 a 0 {factor * 10}\nR1 a b {10 / hold}\nX1 b 0 {part.value}\n"
                ".tran 0 60 0 50m", part.value)
        amps = -s["i(v1)"].y
        assert amps[1] > 0.6 * factor * hold                # it starts cold
        assert (amps[-1] < 0.3 * factor * hold) == trips


@named("A4988", "DRV8825", "TMC2208", "TMC2209", "TB6600", "TB67S109")
def test_stepper_driver(logic_sim, part):
    """The set current flows, turns with the steps, and stops while EN is high."""
    s = run(f"V1 vm 0 24\nV2 st 0 PULSE(0 3.3 5m 1u 1u 1m 5m)\nV3 en 0 PULSE(0 3.3 40m 1u 1u 1 2)\n"
            f"X1 vm 0 st 0 en a1 a2 b1 b2 {part.value} I=1\nL1 a1 x 3m\nR1 x a2 1.5\nL2 b1 y 3m\n"
            "R2 y b2 1.5\n.tran 0 60m 0 20u", part.value)
    t = s["v(x)"].t
    a, b = ((s[f"v({p})"].y - s[f"v({q})"].y) / 1.5 for p, q in (("x", "a2"), ("y", "b2")))
    on = (t > 10e-3) & (t < 39e-3)
    assert max(a[on]) > 0.6 and min(a[on]) < -0.6 and max(b[on]) > 0.6 and min(b[on]) < -0.6
    off = t > 55e-3
    assert max(abs(a[off])) < 0.02 and max(abs(b[off])) < 0.02


@named("FOD3120", "TLP250", "HCPL3120", "TLP350", "TLP352", "HCPL3180")
def test_gate_optocoupler(logic_sim, part):
    delay = float(re.search(r"([\d.]+) ns", part.info)[1]) * 1e-9
    s = run(f"V1 vdd 0 18\nI1 0 a PULSE(0 10m 5u 10n 10n 5u 1)\nX1 a 0 vdd g 0 {part.value}\n"
            "C1 g 0 1n\nR1 g 0 100k\n.tran 0 15u 0 10n", part.value)
    y = s["v(g)"]
    assert np.interp([4.9e-6, 9e-6, 14e-6], y.t, y.y) == pytest.approx([0, 18, 0], abs=0.6)
    rise = y.t[np.argmax(y.y > 9)]
    assert rise - 5e-6 == pytest.approx(delay, rel=0.35)


@named("SN754410", "TB6612FNG")
def test_half_bridges(logic_sim, part):
    for level, low, high in ((3.3, 9, 12), (0, -0.1, 1.5)):
        s = run(f"V1 vs 0 12\nV2 vl 0 5\nV3 in 0 {level}\nV4 en 0 5\nX1 in en vl vs 0 out {part.value}\n"
                "R1 out m 12\nV5 m 0 6\n.tran 100u", part.value)
        assert low < last(s, "v(out)") < high
