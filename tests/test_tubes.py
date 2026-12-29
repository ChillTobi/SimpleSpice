"""Electron tubes work at their published operating points."""

import numpy as np
import pytest
from test_library import last, run

from simplespice.library import library

PARTS = [p for p in library().parts.values() if p.category == "Tubes"]
# anode and grid voltage, anode current in mA
TRIODES = {"12AX7": (250, -2, 1.2), "12AU7": (250, -8.5, 10.5), "12AT7": (250, -2, 10),
           "12AY7": (250, -4, 3), "6SN7": (250, -8, 9), "6DJ8": (90, -1.3, 15),
           "300B": (300, -61, 60), "2A3": (250, -45, 60), "TRIODE": (250, -2, 1.2)}
# anode, second grid and first grid voltage, their currents in mA
PENTODES = {"EL34": (250, 250, -13.5, 100, 14.9), "EL84": (250, 250, -7.3, 48, 5.5),
            "6L6GC": (250, 250, -14, 72, 5), "6V6": (250, 250, -12.5, 45, 4.5),
            "KT88": (250, 250, -15, 140, 3), "6550": (250, 250, -14, 140, 12),
            "EF86": (250, 140, -2.2, 3, 0.6), "PENTODE": (250, 250, -13.5, 100, 14.9)}


def of(kind):
    return [p for p in PARTS if p.kind == kind]


@pytest.mark.parametrize("part", of("Triode"), ids=lambda p: p.id)
def test_triode(logic_sim, part):
    va, vg, amps = TRIODES[part.id]

    def current(anode, grid):
        s = run(f"Va a 0 {anode}\nVg g 0 {grid}\nX1 a g 0 {part.value}\n.tran 1u", part.value)
        return -last(s, "i(va)")
    assert current(va, vg) * 1e3 == pytest.approx(amps, rel=0.05)
    gm = (current(va, vg + 0.05) - current(va, vg - 0.05)) / 0.1
    assert gm == pytest.approx(part.specs["Gm"], rel=0.08)
    gain = gm * 10 / (current(va + 5, vg) - current(va - 5, vg))
    assert gain == pytest.approx(part.specs["Mu"], rel=0.2)
    assert current(va, -200) < 1e-5


@pytest.mark.parametrize("part", of("Pentode"), ids=lambda p: p.id)
def test_pentode(logic_sim, part):
    va, vs, vg, anode, screen = PENTODES[part.id]

    def currents(anode, grid):
        s = run(f"Va a 0 {anode}\nVs s 0 {vs}\nVg g 0 {grid}\nX1 a s g 0 {part.value}\n.tran 1u",
                part.value)
        return -last(s, "i(va)") * 1e3, -last(s, "i(vs)") * 1e3
    here = currents(va, vg)
    assert here == pytest.approx((anode, screen), rel=0.06)
    gm = (currents(va, vg + 0.05)[0] - currents(va, vg - 0.05)[0]) / 0.1
    assert gm == pytest.approx(part.specs["Gm"] * 1e3, rel=0.08)
    assert currents(va + 50, vg)[0] < 1.08 * here[0]                # nearly a current source
    low = currents(10, vg)
    assert low[0] < 0.6 * here[0] and low[1] > here[1]              # then the screen takes over


@pytest.mark.parametrize("part", of("Rectifier tube"), ids=lambda p: p.id)
def test_rectifier_tube(logic_sim, part):
    volts, amps = {"RECTUBE": (17, 225), "GZ34": (17, 225), "5U4GB": (44, 225), "5Y3GT": (60, 125),
                   "EZ81": (20, 150), "EZ90": (22, 70)}[part.id]
    s = run(f"V1 a 0 {volts}\nV2 b 0 -100\nX1 a b 0 {part.value}\n.tran 1u", part.value)
    assert -last(s, "i(v1)") * 1e3 == pytest.approx(amps, rel=0.01)
    assert abs(last(s, "i(v2)")) < 1e-5


def test_preamplifier_stage(logic_sim):
    """A 12AX7 with 100 kilohms at 250 V amplifies about 60 times."""
    s = run("Vb b 0 250\nR1 b a 100k\nX1 a g k 12AX7\nR2 k 0 1.5k\nC1 k 0 100u\nRg g 0 1Meg\n"
            "V1 g 0 SIN(0 0.1 1k)\n.tran 0 5m 0 5u", "12AX7")["v(a)"]
    assert 50 < float(np.ptp(s.y)) / 0.2 < 72 and 120 < float(s.y.mean()) < 200
