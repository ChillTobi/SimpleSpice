"""Comparators, measuring amplifiers and gate drivers against their datasheets."""

from pathlib import Path

import numpy as np
import pytest
from test_74hc import edge
from test_library import last, run

import simplespice


@pytest.mark.parametrize("name, delay", [("LM2903", 0.45), ("LMV331", 0.25), ("TLV1701", 0.51)])
def test_open_collector_comparators(logic_sim, name, delay):
    """Delays in us at an overdrive of 100 mV."""
    s = run("Vp p 0 5\nV1 a 0 PULSE(1.9 2.1 5u 1n 1n 5u 20u)\nVr r 0 2\nR1 p o 5.1k\nC1 o 0 15p\n"
            f"X1 a r p 0 o {name}\n.tran 0 15u 0 20n", name)
    y = s["v(o)"]
    delays = [edge(y, 2.5, 5e-6) - 5e-6, edge(y, 2.5, 10e-6) - 10e-6]
    assert np.mean(delays) * 1e6 == pytest.approx(delay, rel=0.4)
    assert np.interp([4.9e-6, 9.9e-6], y.t, y.y) == pytest.approx([0, 5], abs=0.1)


def test_tlv3501(logic_sim):
    s = run("Vp p 0 5\nV1 a 0 PULSE(1.92 2.02 20n 0.1n 0.1n 20n 1)\nVr r 0 2\n"
            "C1 o 0 5p\nX1 a r p 0 o TLV3501\n.tran 0 60n 0 0.1n", "TLV3501")
    y = s["v(o)"]
    assert edge(y, 2.5, 10e-9) == pytest.approx(24.5e-9, abs=1e-9)
    assert np.interp([10e-9, 39e-9], y.t, y.y) == pytest.approx([0, 5], abs=0.05)


@pytest.mark.parametrize("ground, low", [("0", 0), ("n", -15)])
def test_lm311_switches_to_ground_or_the_negative_supply(logic_sim, ground, low):
    s = run("Vp p 0 15\nVn n 0 -15\nVl l 0 5\nR1 l o 1k\nV1 a 0 PULSE(-0.1 0.1 5u 1n 1n 5u 20u)\n"
            f"X1 a 0 p n o {ground} LM311\n.tran 0 9u 0 10n", "LM311")
    y = s["v(o)"]
    assert np.interp([4e-6, 8.9e-6], y.t, y.y) == pytest.approx([low + 0.1, 5], abs=0.2)
    assert edge(y, 0, 5e-6) - 5e-6 < 0.3e-6 if low else edge(y, 2.5, 5e-6) - 5e-6 < 0.2e-6


def test_lm311_at_50_milliamps(logic_sim):
    """0.75 V: the datasheet."""
    s = run("Vp p 0 15\nVn n 0 -15\nI1 0 o 50m\nX1 n p p n o 0 LM311\n.tran 10u", "LM311")
    assert last(s, "v(o)") == pytest.approx(0.75, abs=0.1)


@pytest.mark.parametrize("name, gain, band", [("INA180A1", 20, 350e3), ("INA180A4", 200, 105e3),
                                              ("SENSEAMP Gain=50 BW=300k", 50, 300e3)])
def test_current_sense_amplifiers(logic_sim, name, gain, band):
    circuit = f"Vs s 0 5\nVb b 0 12\nX1 b l s 0 o {name}\n"
    model = name.split()[0]
    s = run(circuit + "R1 b l 10m\nI1 l 0 1\n.tran 10u", model)
    assert last(s, "v(o)") == pytest.approx(gain * 10e-3, rel=0.01, abs=1e-3)
    s = run(circuit + f"R1 b l 10m\nI1 l 0 1 AC 1\n.ac lin 1 {band} {band}", model)
    assert abs(s["v(o)"].y[0]) == pytest.approx(gain * 10e-3 / 2 ** 0.5, rel=0.05)
    s = run(circuit + "R1 b l 1\nI1 l 0 1\n.tran 10u", model)       # too much
    assert last(s, "v(o)") == pytest.approx(4.98, abs=0.02)


def test_ina240_measures_both_directions(logic_sim):
    for amps in (1, -1):
        s = run(f"Vs s 0 5\nVb b 0 48\nR1 b l 10m\nI1 l 0 {amps}\nX1 b l s 0 s 0 o INA240A2\n"
                ".tran 20u", "INA240A2")
        assert last(s, "v(o)") == pytest.approx(2.5 + amps * 0.5, abs=0.01)


@pytest.mark.parametrize("name, resistor", [("INA128", 50e3), ("AD620", 49.4e3)])
@pytest.mark.parametrize("gain, band", [(1, 1.1e6), (100, 160e3)])
def test_instrumentation_amplifiers(logic_sim, name, resistor, gain, band):
    pins = "Vp p 0 15\nVn n 0 -15\nR2 o 0 10k\n"
    if gain > 1:
        pins += f"Rg g1 g2 {resistor / (gain - 1)}\n"
    s = run(f"{pins}V1 a 0 {2 + 1 / gain}\nV2 b 0 2\nX1 a b g1 g2 p n o 0 {name}\n.tran 100u", name)
    assert last(s, "v(o)") == pytest.approx(1, abs=0.01)            # 2 V at both do not matter
    s = run(f"{pins}V1 a 0 AC 1\nX1 a 0 g1 g2 p n o 0 {name}\n.ac dec 40 1k 10Meg", name)
    y = abs(s["v(o)"].y)
    assert y[0] == pytest.approx(gain, rel=0.01)
    corner = s["v(o)"].t[np.argmax(y < gain / 2 ** 0.5)]
    assert corner == pytest.approx(band, rel=0.45)


@pytest.mark.parametrize("name, on, off, amps", [("UCC27517", 13, 13, 4), ("UCC27524", 17, 17, 5),
                                                 ("TC4427", 30, 30, 1.5), ("GATEDRV", 20, 20, 2)])
def test_gate_drivers(logic_sim, name, on, off, amps):
    s = run(f"Vd d 0 12\nV1 a 0 PULSE(0 3.3 100n 1n 1n 200n 1)\nX1 a d 0 o {name}\nC1 o 0 100p\n"
            ".tran 0 500n 0 0.5n", name)
    y = s["v(o)"]
    assert edge(y, 6, 50e-9) * 1e9 - 100 == pytest.approx(on, abs=4)
    assert edge(y, 6, 290e-9) * 1e9 - 301 == pytest.approx(off, abs=4)
    assert np.interp([90e-9, 290e-9, 490e-9], y.t, y.y) == pytest.approx([0, 12, 0], abs=0.05)
    s = run(f"Vd d 0 12\nV1 a 0 PULSE(0 3.3 100n 1n 1n 5u 1)\nX1 a d 0 o {name}\nC1 o 0 100n\n"
            ".tran 0 5u 0 2n", name)
    assert np.gradient(s["v(o)"].y, s["v(o)"].t).max() * 100e-9 == pytest.approx(amps, rel=0.1)


def test_gate_driver_waits_for_its_supply(logic_sim):
    s = run("Vd d 0 PWL(0 0 10u 10)\nV1 a 0 5\nX1 a d 0 o UCC27517\nR1 o 0 10k\n.tran 0 10u 0 10n",
            "UCC27517")
    assert edge(s["v(o)"], 3, 1e-6) == pytest.approx(4.1e-6, abs=0.1e-6)


def test_inverting_gate_driver(logic_sim):
    for level, out in ((0, 12), (5, 0)):
        s = run(f"Vd d 0 12\nV1 a 0 {level}\nX1 a d 0 o TC4426\n.tran 1u", "TC4426")
        assert last(s, "v(o)") == pytest.approx(out, abs=0.05)


BRIDGE = """Vcc c 0 12
Vbus bus 0 100
D1 c vb DB
C1 vb vs 1u IC=11
S1 bus vs ho vs SW
S2 vs 0 lo 0 SW
Rl vs 0 100
Ch ho vs 1n
Cl lo 0 1n
.model DB D(Is=1n)
.model SW SW(Ron=0.1 Roff=1Meg Vt=6 Vh=0.5)
"""


@pytest.mark.parametrize("name, on", [("LM5109B", 32), ("IR2101", 160), ("IR2110", 120),
                                      ("HALFDRV", 50)])
def test_half_bridge_drivers(logic_sim, name, on):
    s = run(BRIDGE + "Vh h 0 PULSE(0 5 1u 1n 1n 2u 10u)\nVl l 0 PULSE(0 5 4u 1n 1n 2u 10u)\n"
            f"X1 h l c 0 vb ho vs lo {name}\n.tran 0 7u 0 5n uic", name)
    t, high = s["v(ho)"].t, s["v(ho)"].y - s["v(vs)"].y
    assert np.interp([0.9e-6, 2.5e-6, 3.9e-6], t, high) == pytest.approx([0, 11, 0], abs=1)
    assert np.interp([3.9e-6, 5.5e-6, 6.9e-6], t, s["v(lo)"].y) == pytest.approx([0, 12, 0], abs=0.3)
    assert np.interp(2.5e-6, t, s["v(vs)"].y) == pytest.approx(100, abs=1)
    start = t[np.argmax(high > 1)]
    assert start * 1e9 - 1000 == pytest.approx(on, abs=25)


def test_ir2104_leaves_a_pause(logic_sim):
    s = run(BRIDGE + "Vh h 0 PULSE(0 5 3u 1n 1n 4u 10u)\nVs sd 0 PWL(0 5 9u 5 9.01u 0)\n"
            "X1 h sd c 0 vb ho vs lo IR2104\n.tran 0 10u 0 5n uic", "IR2104")
    t, high, low = s["v(ho)"].t, s["v(ho)"].y - s["v(vs)"].y, s["v(lo)"].y
    assert np.interp([2.9e-6, 5e-6, 8.5e-6, 9.9e-6], t, low) == pytest.approx([12, 0, 12, 0], abs=0.3)
    assert np.interp([2.9e-6, 5e-6, 8.5e-6], t, high) == pytest.approx([0, 11, 0], abs=1)
    off, on = t[(t > 3e-6) & (low < 6)][0], t[(t > 3e-6) & (high > 6)][0]
    assert (on - off) * 1e9 == pytest.approx(520, abs=50)


@pytest.mark.parametrize("start, bus", [(4.95, 48.05), (5, 48), (5.0174, 47.9), (5.05, 48.13),
                                        (5.08, 47.87)])
def test_half_bridge_at_any_moment(logic_sim, start, bus):
    """Tiny steps after an edge of the input, with MOSFETs at a stiff supply."""
    from simplespice.schematic import Schematic
    from simplespice.simulate import simulate
    path = Path(simplespice.__file__).parent / "examples" / "half_bridge.asc"
    text = Schematic.parse(path.read_text(encoding="utf-8")).netlist().text
    text = text.replace("PULSE(0 5 5u", f"PULSE(0 5 {start}u").replace("V3 bus 0 48", f"V3 bus 0 {bus}")
    result = simulate(text.replace(".tran 0 1m", ".tran 0 60u"))
    assert result["V(sw)"].y.max() == pytest.approx(bus, abs=1.5)
