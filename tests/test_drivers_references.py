"""Gate drivers, half-bridge drivers, and converters that work like another one."""

import re
from pathlib import Path

import numpy as np
import pytest
import test_converters
from test_library import last, run

import simplespice.library
from simplespice.library import library

P = library().parts
LIB = (Path(simplespice.library.__file__).parent / "regulators_drivers.lib").read_text(encoding="utf-8")
NEW = [P[n] for n in re.findall(r"^\.subckt (\S+)", LIB, re.M)]


def of(*kinds):
    return pytest.mark.parametrize("part", [p for p in NEW if p.kind in kinds], ids=lambda p: p.id)


@of("Gate driver")
def test_gate_driver(logic_sim, part):
    """Its delay, its two levels, and how fast it charges a large gate."""
    least, most = part.specs["Vmin"], part.specs["Vmax"]
    volts, delay = min(12.0, most), part.specs["Tdel"]
    s = run(f"V1 v 0 {volts}\nV2 i 0 PULSE(0 3.3 100n 1n 1n 400n)\nX1 i v 0 o {part.value}\n"
            "C1 o 0 100p\n.tran 0 1u 0 0.5n", part.value)["v(o)"]
    inverting = part.symbol == "gatedrvn"
    low, high = np.interp([90e-9, 480e-9], s.t, s.y)[::-1 if inverting else 1]
    assert low < 0.05 and high > volts - 0.05
    change = s.t[(s.t > 100e-9) & ((s.y > volts / 2) != inverting)][0] - 100.5e-9
    assert change == pytest.approx(delay, abs=0.3 * delay + 4e-9)
    # 10 nF from its largest current
    s = run(f"V1 v 0 {volts}\nV2 i 0 PULSE(0 3.3 100n 1n 1n 3u)\nX1 i v 0 o {part.value}\n"
            "C1 o 0 10n\n.tran 0 6u 0 2n", part.value)["v(o)"]
    slope = np.gradient(s.y, s.t)
    amps = 10e-9 * slope.max(), -10e-9 * slope.min()
    said = re.search(r"up to ([\d.]+) A on and ([\d.]+) A off", part.info)
    on, off = float(said[1]), float(said[2])
    assert amps[0] == pytest.approx(on, rel=0.35)
    assert amps[1] == pytest.approx(off, rel=0.35)
    # below its smallest supply voltage it stays off
    s = run(f"V1 v 0 {0.6 * least}\nV2 i 0 {0 if inverting else 3.3}\nX1 i v 0 o {part.value}\n"
            "R1 o 0 10k\n.tran 1u", part.value)
    assert last(s, "v(o)") < 0.2


@of("Half-bridge driver")
def test_half_bridge_driver(logic_sim, part):
    """The upper output rides on VS, with the diode inside or one outside."""
    volts = min(12.0, part.specs["Vmax"])
    outside = "" if "is inside" in part.info else "Dx v vb DX\n.model DX D(Is=1n Rs=1)\n"
    s = run(f"V1 v 0 {volts}\nVh h 0 PULSE(0 3.3 3u 5n 5n 1.5u 5u)\n"
            "Vl l 0 PULSE(0 3.3 0.2u 5n 5n 2.5u 5u)\n"
            f"X1 h l v 0 vb ho vs lo {part.value}\n{outside}Cb vb vs 100n\nC1 ho vs 1n\nC2 lo 0 1n\n"
            "S1 bus vs ho vs SW\nS2 vs 0 lo 0 SW\nVb bus 0 48\n"
            ".model SW SW(Ron=0.1 Roff=1Meg Vt=2 Vh=0.5)\n.tran 0 10u 0 4n", part.value)

    def at(name, t):
        return float(np.interp(t, s[name].t, s[name].y))
    assert at("v(vs)", 9.2e-6) == pytest.approx(48, abs=0.3)
    assert volts - 1.6 < at("v(ho)", 9.2e-6) - at("v(vs)", 9.2e-6) < volts
    assert at("v(lo)", 9.2e-6) < 0.1
    assert at("v(vs)", 7.2e-6) < 0.3 and at("v(lo)", 7.2e-6) > volts - 0.1
    lower = s["v(lo)"]
    late = lower.t > 5.2e-6
    delay = lower.t[late][lower.y[late] > volts / 2][0] - 5.2025e-6
    assert 0.6 * part.specs["Tdel"] < delay < 1.6 * part.specs["Tdel"] + 15e-9


RAIL = [p for p in NEW if p.kind == "ADC, supply as reference"]


@pytest.mark.parametrize("part", RAIL, ids=lambda p: p.id)
def test_serial_adc(logic_sim, part):
    shift = re.search(r"Rshift=(\d+)", part.info)
    test_converters.test_serial_adc(logic_sim, part.value, test_converters.RAIL, 10e6, 16,
                                    int(part.specs["Bits"]), int(shift[1]) if shift else 0)


@pytest.mark.parametrize("name", ["ADS8325", "ADS8326"])
def test_serial_adc_with_reference(logic_sim, name):
    test_converters.test_serial_adc(logic_sim, name, test_converters.PAIR, 2e6, 24, 16, 2)


@pytest.mark.parametrize("name, bits, spare", [("DAC5311", 8, 4), ("DAC6311", 10, 2),
                                               ("DAC7311", 12, 0)])
def test_serial_dac(logic_sim, name, bits, spare):
    test_converters.test_serial_dac(logic_sim, name, bits, 16, spare, 1, "", 5, 0)


@of("DAC, supply as reference", "ADC, supply as reference", "ADC with serial output")
def test_like_its_model(part):
    """They have the pins and the bits of the part whose model they use."""
    base = re.search(rf"\.subckt {part.id} .*?\nX1 .* (\S+)\n", LIB)[1]
    assert P[base].symbol == part.symbol and P[base].specs["Bits"] == part.specs["Bits"]
