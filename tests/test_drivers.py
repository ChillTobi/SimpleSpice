"""More thyristors, diodes, controllers, drivers and switches do what they should."""

import numpy as np
import pytest
from test_library import last, run

from simplespice.library import library

P = library().parts


def at(s, name, *times):
    y = s[name]
    return [float(np.interp(t, y.t, y.y)) for t in times]


THYRISTORS = [p for p in P.values() if p.kind in ("Thyristor", "Triac")
              and p.id.startswith(("TYN", "BTA08", "BTA12", "BTA24", "BTA41", "Z01", "P0102"))]


@pytest.mark.parametrize("part", THYRISTORS, ids=lambda p: p.id)
def test_gate_current(logic_sim, part):
    volts, amps, gate = 0.5 * part.specs["VDRM"], part.specs["ITrms"], part.specs["IGT"]

    def anode(factor):
        s = run(f"V1 s 0 SIN(0 {volts} 50)\nR1 s a {volts / amps}\n"
                f"I1 0 g PULSE(0 {gate * factor} 3m 1u 1u 100u 20m)\nX1 a g 0 {part.value}\n.tran 25m",
                part.value)
        return at(s, "v(a)", 5e-3, 15e-3)
    assert anode(0.5)[0] > 0.8 * volts
    on, off = anode(2.5)
    assert 0.7 < on < 2 and off < -0.8 * volts


def test_snubberless_triac_needs_the_right_quadrant(logic_sim):
    def on(name, gate):
        s = run(f"V1 s 0 24\nR1 s a 10\nI1 0 g PULSE(0 {gate} 1m 1u 1u 1m 1)\nX1 a g 0 {name}\n.tran 5m",
                name)
        return last(s, "v(a)") < 3
    assert on("BTA12-600B", -40e-3) and on("BTA12-600BW", -40e-3)

    def fourth(name):
        s = run(f"V1 s 0 -24\nR1 s a 10\nI1 0 g PULSE(0 80m 1m 1u 1u 1m 1)\nX1 a g 0 {name}\n.tran 5m",
                name)
        return last(s, "v(a)") > -3
    assert fourth("BTA12-600B") and not fourth("BTA12-600BW")


@pytest.mark.parametrize("name, amps, volts", [
    ("MUR820", 8, 0.91), ("MUR860", 8, 1.32), ("MURS320", 3, 0.83), ("MUR1100E", 1, 1.3),
    ("RHRP8120", 8, 2.5), ("STTH1L06", 1, 1.1), ("MBR0540", 0.5, 0.48), ("MBR1645", 16, 0.6),
    ("BAS70", 1e-3, 0.38), ("STPS5L60", 5, 0.47), ("STPSC8H065", 8, 1.56), ("STPSC20H12", 20, 1.35)])
def test_forward_voltage(logic_sim, name, amps, volts):
    s = run(f"I1 0 a {amps}\nD1 a 0 {name}\n.tran 1u", name)
    assert last(s, "v(a)") == pytest.approx(volts, rel=0.08)


@pytest.mark.parametrize("name, amps, volts", [("W06G", 1, 0.93), ("GBU8J", 8, 0.95),
                                               ("KBPC5010", 25, 1.0)])
def test_bridge(logic_sim, name, amps, volts):
    s = run(f"I1 0 a {amps}\nX1 a 0 p n {name}\nV1 p n 0\n.tran 1u", name)
    assert last(s, "v(a)") == pytest.approx(2 * volts, rel=0.08)


def test_optotriac_waits_for_zero_volts(logic_sim):
    def volts(name):
        s = run(f"V1 s 0 SIN(0 325 50)\nR1 s a 10k\nI1 0 l PULSE(0 15m 3m 1u 1u 40m 1)\n"
                f"X1 l 0 a 0 {name}\n.tran 20m", name)
        return at(s, "v(a)", 5e-3, 15e-3)
    now, later = volts("MOC3052"), volts("MOC3062")
    assert now[0] < 2 and later[0] > 300 and later[1] > -2


def test_solid_state_relays(logic_sim):
    s = run("V1 s 0 SIN(0 325 50)\nVi i 0 PULSE(0 5 3m 1u 1u 30m 1)\nX1 i 0 s o SSR_AC\nR1 o 0 23\n"
            ".tran 0 60m 0 20u", "SSR_AC")
    assert at(s, "v(o)", 5e-3, 15e-3, 35e-3, 55e-3) == pytest.approx([0, -324, -324, 0], abs=2)
    s = run("V1 s 0 24\nVi i 0 PULSE(0 5 1m 1u 1u 2m 1)\nX1 i 0 s o SSR_DC\nR1 o 0 5\n"
            ".tran 0 5m 0 5u", "SSR_DC")
    assert at(s, "v(o)", 0.5e-3, 2e-3, 4.5e-3) == pytest.approx([0, 23.9, 0], abs=0.05)


def test_optocouplers_with_logic_output(logic_sim):
    s = run("Vc c 0 5\nR1 c o 270\nI1 0 a PULSE(0 1.6m 10u 10n 10n 50u 1)\nX1 a 0 c o 0 H11L1\n"
            ".tran 100u", "H11L1")
    assert at(s, "v(o)", 5e-6, 40e-6, 90e-6) == pytest.approx([5, 0.2, 5], abs=0.1)
    s = run("Vd d 0 18\nI1 0 a PULSE(0 10m 1u 10n 10n 4u 1)\nX1 a 0 d o 0 FOD3120\nRg o g 5\n"
            "Cg g 0 10n\n.tran 0 7u 0 5n", "FOD3120")
    assert at(s, "v(o)", 0.9e-6, 2e-6, 6.5e-6) == pytest.approx([0, 18, 0], abs=0.2)
    assert 2 < float(np.abs(s["i(rg)"].y).max()) < 3


def test_sg3525(logic_sim):
    """40 kHz with 3.6 kilohms and 10 nF; the outputs take turns."""
    s = run("Vc vc 0 20\nX1 0 vf sy os ct rt ds ss cp sd oa 0 vc ob vc rf SG3525A\nRt rt 0 3.6k\n"
            "Ct ct 0 10n\nRd ds ct 1\nCs ss 0 1n\nVcm x 0 2.1\nRx x cp 10\nCa oa 0 1n\nCb ob 0 1n\n"
            "Vf vf 0 2\n.tran 0 0.6m 0 200n", "SG3525A")
    t = np.linspace(0.3e-3, 0.6e-3, 30001)
    a, b = (np.array(at(s, name, *t)) > 10 for name in ("v(oa)", "v(ob)"))
    rises = t[np.flatnonzero(np.diff(a.astype(int)) == 1)]
    assert 1 / np.diff(rises).mean() == pytest.approx(20e3, rel=0.06)
    assert a.mean() == pytest.approx(0.25, abs=0.03) and b.mean() == pytest.approx(0.25, abs=0.03)
    assert not (a & b).any() and last(s, "v(rf)") == pytest.approx(5.1, abs=0.05)


def test_shift_register_with_power_outputs(logic_sim):
    bits = [1, 1, 0, 0, 1, 0, 0, 0]                         # the first one ends at D7
    data = " ".join(f"{k}u {5 * b} {k + 0.99}u {5 * b}" for k, b in enumerate(bits))
    s = run(f"Vc c 0 5\nVl l 0 24\nVs s 0 PWL({data})\nVk k 0 PULSE(0 5 0.5u 5n 5n 0.5u 1u 8)\n"
            "Vr r 0 PULSE(0 5 9u 5n 5n 1u 1)\nVg g 0 PULSE(0 5 14u 5n 5n 1u 1)\n"
            "X1 s k r c g d0 d1 d2 d3 d4 d5 d6 d7 so c 0 TPIC6B595\n"
            + "\n".join(f"R{i} l d{i} 240" for i in range(8)) + "\n.tran 0 14.9u 0 20n", "TPIC6B595")
    on = [at(s, f"v(d{i})", 12e-6)[0] < 1 for i in range(8)]
    assert on == [bool(b) for b in reversed(bits)]
    assert all(at(s, f"v(d{i})", 14.8e-6)[0] > 23 for i in range(8))


@pytest.mark.parametrize("name, high", [("SN75451B", "0001"), ("SN75452B", "1110"),
                                        ("SN75453B", "0111"), ("SN75454B", "1000")])
def test_gates_with_power_output(logic_sim, name, high):
    s = run("Vc c 0 5\nVl l 0 24\nR1 l y 80\nVa a 0 PULSE(0 5 1u 5n 5n 1u 2u)\n"
            f"Vb b 0 PULSE(0 5 2u 5n 5n 2u 4u)\nX1 a b y c 0 {name}\n.tran 0 4u 0 10n", name)
    levels = at(s, "v(y)", 0.5e-6, 1.5e-6, 2.5e-6, 3.5e-6)
    assert levels == pytest.approx([24 if x == "1" else 0.5 for x in high], abs=0.15)


@pytest.mark.parametrize("pmode, one, two, turn", [
    (0, 0, 1, 0), (0, 1, 1, 1), (0, 1, 0, -1), (5, 0, 0, 0), (5, 1, 0, 1), (5, 0, 1, -1), (5, 1, 1, 0)])
def test_drv8876(logic_sim, pmode, one, two, turn):
    s = run(f"Vm m 0 24\nVs s 0 5\nVa a 0 {5 * one}\nVb b 0 {5 * two}\nVp p 0 {pmode}\nVr vr 0 3.3\n"
            "Ri ip 0 1.5k\nR1 o1 x 12\nL1 x o2 1m\nX1 m s a b p vr ip 0 o1 o2 DRV8876\n"
            ".tran 0 0.6m 0 0.5u", "DRV8876")
    amps = last(s, "i(l1)")
    assert amps == pytest.approx(1.89 * turn, abs=0.06)
    assert last(s, "v(ip)") == pytest.approx(1.5 * abs(amps), abs=0.05)


@pytest.mark.parametrize("name, pins, extra", [
    ("DRV8876", "m s a 0 s vr ip 0 o1 o2", "Vs s 0 5\nVr vr 0 1.5\nRi ip 0 1.5k"),
    ("DRV8871", "m a 0 il 0 o1 o2", "Ri il 0 64k")])
def test_current_limit(logic_sim, name, pins, extra):
    s = run(f"Vm m 0 24\nVa a 0 5\n{extra}\nR1 o1 x 3\nL1 x o2 1m\nX1 {pins} {name}\n.tran 0 1m 0 0.2u",
            name)
    y = s["i(l1)"]
    assert 0.9 < float(y.y[y.t > 0.5e-3].min()) and float(y.y.max()) < 1.1


def test_isolated_amplifiers(logic_sim):
    net = ("V1 a g 5\nVg g 0 100\nV2 b 0 5\nVi i g PULSE(0 {} 10u 0.1u 0.1u 1 1)\n"
           "X1 i g a g p n b 0 {}\nR1 p n 10k\n.tran 0 50u 0 50n")
    for name, volts, gain in (("AMC1200", 0.2, 8), ("AMC1311", 1.5, 1)):
        s = run(net.format(volts, name), name)
        out = [p - n for p, n in zip(at(s, "v(p)", 9e-6, 45e-6), at(s, "v(n)", 9e-6, 45e-6))]
        assert out == pytest.approx([0, gain * volts], abs=0.01)


def test_switches(logic_sim):
    drive = "Vi i 0 PULSE(0 5 1u 1n 1n 1u 1)\n.tran 0 2u 0 5n\n"
    for name in ("TS5A23157", "74LVC1G3157"):
        s = run(drive + f"V1 v 0 5\nVa a 0 4\nVb b 0 1\nX1 c a b i v 0 {name}\nR1 c 0 1k", name)
        assert at(s, "v(c)", 0.5e-6, 1.5e-6) == pytest.approx([1, 4], rel=0.02)
    s = run(drive + "V1 v 0 5\nVa a 0 4\nX1 a c i v 0 74LVC1G66\nR1 c 0 1k", "74LVC1G66")
    assert at(s, "v(c)", 0.5e-6, 1.5e-6) == pytest.approx([0, 3.98], abs=0.03)
    for name, levels in (("TMUX6111", [-9.88, 0]), ("TMUX6112", [0, -9.88])):
        s = run(drive + f"V1 v 0 15\nV2 w 0 -15\nVa a 0 -10\nX1 a c i v w 0 {name}\nR1 c 0 10k", name)
        assert at(s, "v(c)", 0.5e-6, 1.5e-6) == pytest.approx(levels, abs=0.05)


@pytest.mark.parametrize("name, pins, high", [
    ("74LVC1G10", "a b h y", "1110"), ("74LVC1G11", "a b h y", "0001"), ("74LVC1G06", "a y", "1010"),
    ("74LVC1G07", "a y", "0101"), ("74LVC1G79", "b a y", "0001")])
def test_small_gates(logic_sim, name, pins, high):
    s = run("Va a 0 PULSE(0 3.3 1u 1n 1n 1u 2u)\nVb b 0 PULSE(0 3.3 1.9u 1n 1n 2.1u 9u)\nVh h 0 3.3\n"
            f"X1 {pins} {name}\nR1 y h 1k\n.tran 0 4u 0 2n", name)
    levels = at(s, "v(y)", 0.5e-6, 1.5e-6, 2.5e-6, 3.5e-6)
    assert "".join("1" if v > 1.65 else "0" for v in levels) == high
