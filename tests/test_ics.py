# ruff: noqa: E501 - netlists are easier to read in long lines
"""The chips of ics.lib do what their descriptions say."""

import re
import subprocess
import sys
from pathlib import Path

import numpy as np
import pytest
from test_chips import at, crossings, mean
from test_devices import falling, last
from test_library import run
from test_rf import tone

from simplespice.library import library

ROOT = Path(__file__).parents[1]
sys.path.insert(0, str(ROOT / "tools"))
import make_ics as ics  # noqa: E402

NAMES = {n for n in re.findall(r"^\.subckt (\S+)", ics.LIB.read_text(encoding="utf-8"), re.M) if not n.startswith("SSP_")}
PARTS = [p for p in library().parts.values() if p.value in NAMES]
SQUARE = "PULSE(0 5 2u 1n 1n 5u 20u)"


def table(name):
    return pytest.mark.parametrize("name", getattr(ics, name))


def test_every_part_is_in_the_catalogue():
    assert {p.value for p in PARTS} == NAMES
    assert len(PARTS) == 391


def test_the_file_is_up_to_date():
    code = ("import sys; sys.path.insert(0, 'tools'); import make_ics as m; "
            "sys.exit(m.text() != m.LIB.read_text(encoding='utf-8'))")
    assert subprocess.run([sys.executable, "-c", code], cwd=ROOT, check=False).returncode == 0


@table("GATES")
def test_gate_driver(logic_sim, name):
    _, _, on, off, low, *_, inverts = ics.GATES[name]
    found = run(f"V1 v 0 {max(low, 12)}\nV2 i 0 {SQUARE}\nX1 i v 0 o {name}\nC1 o 0 100p\n.tran 0 10u 0 2n", name)["v(o)"]
    up, down = crossings(found, 6)[-1], falling(found, 6)[-1]
    first, second = (up, down) if not inverts else (down, up)
    times = (on, off) if not inverts else (off, on)
    assert first - 2e-6 == pytest.approx(times[0] * 1e-9, abs=12e-9)
    assert second - 7.001e-6 == pytest.approx(times[1] * 1e-9, abs=12e-9)
    weak = run(f"V1 v 0 2\nV2 i 0 {0 if inverts else 5}\nX1 i v 0 o {name}\nR1 o 0 1k\n.tran 0 1u", name)["v(o)"]
    assert last(weak) < 0.1


def bridge(name, values):
    """Both MOSFET gates, with the middle of the bridge at 0 and at 100 V."""
    _, _, on, off, _, low, *_ = values
    return max(low, 12), on * 1e-9, off * 1e-9


@table("HALVES")
def test_half_bridge_driver(logic_sim, name):
    volts, on, off = bridge(name, ics.HALVES[name])
    found = run(f"V1 v 0 {volts}\nV2 h 0 {SQUARE}\nV3 l 0 PULSE(5 0 2u 1n 1n 5u 20u)\nV4 s 0 100\nV5 b s {volts}\n"
                f"X1 h l v 0 b o s p {name}\nC1 o s 100p\nC2 p 0 100p\nB1 q 0 V=V(o,s)\n.tran 0 10u 0 5n", name)
    for signal, (first, second) in ((found["v(q)"], (crossings, falling)), (found["v(p)"], (falling, crossings))):
        a, b = (on, off) if first is crossings else (off, on)
        assert first(signal, volts / 2)[-1] - 2e-6 == pytest.approx(a, abs=20e-9)
        assert second(signal, volts / 2)[-1] - 7.001e-6 == pytest.approx(b, abs=20e-9)


@table("SINGLES")
def test_half_bridge_driver_with_one_input(logic_sim, name):
    volts, on, off = bridge(name, ics.SINGLES[name])
    net = (f"V1 v 0 {volts}\nV2 i 0 {SQUARE}\nV3 e 0 {{}}\nV4 s 0 100\nV5 b s {volts}\nX1 i e v 0 b o s p {name}\n"
           "C1 o s 100p\nC2 p 0 100p\nB1 q 0 V=V(o,s)\n.tran 0 10u 0 5n")
    found = run(net.format(5), name)
    high, low = found["v(q)"], found["v(p)"]
    assert crossings(high, 6)[0] - 2e-6 == pytest.approx(on, abs=20e-9) and falling(high, 6)[0] - 7.001e-6 == pytest.approx(off, abs=20e-9)
    assert falling(low, 6)[-1] < crossings(high, 6)[0] and crossings(low, 6)[-1] > falling(high, 6)[0]
    stopped = run(net.format(0), name)
    assert np.abs(stopped["v(q)"].y).max() < 0.1 and np.abs(stopped["v(p)"].y).max() < 0.1


@table("HIGHS")
def test_high_side_driver(logic_sim, name):
    _, _, on, off, *_, inverts = ics.HIGHS[name]
    found = run(f"V1 v 0 12\nV2 i 0 PULSE(0 12 2u 1n 1n 5u 20u)\nV4 s 0 100\nV5 b s 12\nX1 i v 0 b o s {name}\nC1 o s 100p\n"
                "B1 q 0 V=V(o,s)\n.tran 0 10u 0 5n", name)["v(q)"]
    if inverts:
        assert falling(found, 6)[0] - 2e-6 == pytest.approx(off * 1e-9, abs=20e-9)
        assert crossings(found, 6)[-1] - 7.001e-6 == pytest.approx(on * 1e-9, abs=20e-9)
    else:
        assert crossings(found, 6)[0] - 2e-6 == pytest.approx(on * 1e-9, abs=20e-9)
        assert falling(found, 6)[0] - 7.001e-6 == pytest.approx(off * 1e-9, abs=20e-9)


@table("THREES")
def test_driver_for_three_half_bridges(logic_sim, name):
    *_, inverts = ics.THREES[name]
    on, off = (0, 5) if inverts else (5, 0)
    out = " ".join(f"b{k} h{k} s{k}" for k in (1, 2, 3))
    found = run(f"V1 v 0 12\nVa a 0 {on}\nVz z 0 {off}\n" + "\n".join(f"Vs{k} s{k} 0 {50 * k}\nVb{k} b{k} s{k} 12" for k in (1, 2, 3)) +
                f"\nX1 a z z z a open v 0 {out} l1 l2 l3 {name}\nR1 open 0 1G\n.tran 0 5u", name)
    gates = [last(found[f"v(h{k})"]) - 50 * k for k in (1, 2, 3)] + [last(found[f"v(l{k})"]) for k in (1, 2, 3)]
    assert gates == pytest.approx([12, 0, 0, 0, 12, 0], abs=0.1)


@table("ISODRV")
def test_insulated_gate_driver(logic_sim, name):
    count, _, _, delay, low, *_ = ics.ISODRV[name]
    volts = max(low, 15)
    common = f"V1 c 0 5\nV2 i 0 {SQUARE}\nV3 s 0 300\nV4 d s {{}}\n"
    if count == 1:
        net = common + f"X1 c i 0 d o s {name}\n"
    else:
        net = common + f"V5 e 0 {{}}\nX1 i 0 e c 0 d o s d p s {name}\nC2 p s 100p\n"
    net += "C1 o s 100p\nB1 q 0 V=V(o,s)\n.tran 0 10u 0 5n"
    found = run(net.format(volts, 0), name)["v(q)"]
    assert crossings(found, volts / 2)[0] - 2e-6 == pytest.approx(delay * 1e-9, abs=20e-9)
    assert falling(found, volts / 2)[0] - 7.001e-6 == pytest.approx(delay * 1e-9, abs=20e-9)
    assert run(net.format(5, 0), name)["v(q)"].y.max() < 0.1
    if count == 2:
        assert run(net.format(volts, 5), name)["v(q)"].y.max() < 0.1


@table("OPTO")
def test_gate_optocoupler(logic_sim, name):
    _, delay, amps, *_ = ics.OPTO[name]
    net = f"V1 v 0 18\nI1 0 a PULSE(0 {{}}m 2u 1n 1n 5u 20u)\nX1 a 0 v o 0 {name}\nC1 o 0 100p\n.tran 0 10u 0 5n"
    found = run(net.format(3 * amps), name)["v(o)"]
    assert crossings(found, 9)[0] - 2e-6 == pytest.approx(delay * 1e-9, abs=60e-9)
    assert found.y.max() > 17 and last(found) < 0.5
    assert run(net.format(0.6 * amps), name)["v(o)"].y.max() < 1


@table("LOWSIDE")
def test_low_side_switch(name):
    ohms, amps, limit, clamp = ics.LOWSIDE[name]
    found = run(f"V1 g 0 5\nI1 0 d {amps}\nX1 d g 0 {name}\n.tran 0 1m", name)
    assert last(found["v(d)"]) / amps == pytest.approx(ohms, rel=0.08)
    short = run(f"V1 g 0 5\nV2 d 0 12\nX1 d g 0 {name}\n.tran 0 1m", name)
    assert -last(short["i(v2)"]) == pytest.approx(limit, rel=0.03)
    coil = run(f"V1 g 0 PULSE(5 0 2m 1u 1u 1 2)\nV2 v 0 12\nR1 v a {12 / amps}\nL1 a d 1m\nX1 d g 0 {name}\n.tran 0 4m 0 2u", name)
    assert coil["v(d)"].y.max() == pytest.approx(clamp, rel=0.1)
    assert abs(last(coil["i(v2)"])) < 1e-3


@table("HIGHSIDE")
def test_high_side_switch(logic_sim, name):
    ohms, amps, limit, *_, clamp = ics.HIGHSIDE[name]
    net = f"V1 v 0 13\nV2 i 0 {{}}\nX1 v i 0 o {name}\n{{}}\n.tran 0 1m"
    found = run(net.format(5, f"I1 o 0 {amps}\nR1 o 0 10k"), name)
    assert (13 - last(found["v(o)"])) / amps == pytest.approx(ohms, rel=0.08)
    short = run(net.format(5, "R1 o 0 1m"), name)
    assert -last(short["i(v1)"]) == pytest.approx(limit, rel=0.05)
    assert abs(last(run(net.format(0, "R1 o 0 1k"), name)["v(o)"])) < 0.01
    coil = run(f"V1 v 0 13\nV2 i 0 PULSE(5 0 2m 1u 1u 1 2)\nX1 v i 0 o {name}\nR1 o a {13 / amps}\nL1 a 0 {max(1e-3, 0.02 / amps**2)}\n.tran 0 8m 0 2u", name)
    assert 13 - coil["v(o)"].y.min() == pytest.approx(clamp, rel=0.15)


@table("LOADS")
def test_load_switch(name):
    ohms, amps, limit, low, high, rise, inverts = ics.LOADS[name]
    volts, on, off = (5, *((0, 5) if inverts else (5, 0)))
    net = f"V1 v 0 {volts}\nV2 e 0 PULSE({off} {{}} 1m 1u 1u 100m 1)\nX1 v 0 e o {name}\nR1 o 0 {{}}\n.tran 0 {1 + 4 * rise}m 0 {rise}u"
    found = run(net.format(on, volts / amps), name)["v(o)"]
    assert at(found, 0.9e-3) < 0.01
    assert volts - last(found) == pytest.approx(ohms * amps, rel=0.2)
    assert crossings(found, volts / 2)[0] - 1e-3 == pytest.approx(rise * 0.5e-3, rel=0.25)
    short = run(net.format(on, 1e-3), name)
    assert -last(short["i(v1)"]) == pytest.approx(limit, rel=0.05)
    assert last(run(net.format(off, 100), name)["v(o)"]) < 0.01


@table("LDO")
def test_regulator(name):
    """The voltage at half and full load, and the smallest input voltage."""
    volts, most, amps, drop, quiet, *_ = ics.LDO[name]
    plenty = min(most, volts + max(2 * drop, 1.5))
    found = run(f"V1 i 0 {plenty}\nX1 i 0 o {name}\nR1 o 0 {volts / amps}\nC1 o 0 10u\n.tran 10u 10m", name)
    assert last(found["v(o)"]) == pytest.approx(volts, rel=0.02)
    low = run(f"V1 i 0 {volts + drop}\nX1 i 0 o {name}\nI1 o 0 {amps}\nC1 o 0 10u\n.tran 10u 10m", name)
    assert last(low["v(o)"]) == pytest.approx(volts, rel=0.04)
    idle = run(f"V1 i 0 {plenty}\nX1 i 0 o {name}\nR1 o 0 100Meg\n.tran 1u", name)
    assert -last(idle["i(v1)"]) == pytest.approx(quiet, rel=0.1, abs=2e-7)


@table("BUCKS")
def test_step_down(logic_sim, name):
    """12 V to 5 V with half of the largest current."""
    ref, khz, amps, _, _, inside, _ = ics.BUCKS[name]
    coil = 5 * 7 / 12 / (0.3 * amps * khz * 1e3)
    found = run(f"V1 v 0 12\nX1 v s 0 f v {name}\nL1 s o {coil} IC={amps / 2}\nC1 o 0 {max(47e-6, 20 * amps / (khz * 1e3))} IC=5\nR1 o f {(5 / ref - 1) * 1e4}\nR2 f 0 10k\n"
                f"R3 o 0 {10 / amps}\n" + ("" if inside else "D1 0 s DX\n.model DX D(Is=1u N=1.05 Rs=10m)\n") +
                f".tran 0 {400 / khz}m 0 {50 / khz}u uic", name)
    assert mean(found["v(o)"], 300e-3 / khz) == pytest.approx(5, rel=0.03)
    edges = np.diff(crossings(found["v(s)"], 6))
    assert np.median(edges) == pytest.approx(1e-3 / khz, rel=0.1)


@table("BOOSTS")
def test_step_up(logic_sim, name):
    ref, khz, amps, *_ = ics.BOOSTS[name]
    diode, end = "SS34" if amps > 1 else "MBR0540", 1.5e-3 if khz > 700 else 4e-3
    found = run(f"V1 v 0 5\nL1 v w {10e-6 if khz > 700 else 33e-6}\nD1 w o {diode}\nC1 o 0 {min(22, 11 * amps)}u IC=4.7\nR1 o f {(12 / ref - 1) * 10e3}\n"
                f"R2 f 0 10k\nR3 o 0 {300 / amps if khz > 700 else 60}\nX1 v w 0 f en {name}\n.tran 0 {end} 0 200n uic", name, diode)
    assert mean(found["v(o)"], 0.9 * end) == pytest.approx(12, rel=0.03)


@table("OPAMPS")
def test_opamp(name):
    """The output as far as it goes, the slew rate, and the frequency where the gain is 1."""
    mhz, slew, _, ma, low, high, top, bottom, *_ = ics.OPAMPS[name]
    volts = min(high, max(low, 5 if high < 20 else 20))
    supply = f"V1 p 0 {volts / 2}\nV2 0 n {volts / 2}\n"
    ends = [last(run(supply + f"V3 i 0 {x}\nX1 i 0 p n o {name}\nR1 o 0 1Meg\n.tran 1u 1m", name)["v(o)"]) for x in (0.2, -0.2)]
    assert ends == pytest.approx([volts / 2 - top, bottom - volts / 2], abs=0.06)
    found = run(supply + f"V3 i 0 DC 0 AC 1\nX1 i f p n o {name}\nL1 o f 1G\nC1 f 0 1\n.ac lin 3 {0.1 * mhz}Meg {0.3 * mhz}Meg", name)
    assert np.abs(found["v(o)"].y)[1] == pytest.approx(5, rel=0.12)
    assert -last(run(supply + f"X1 0 o p n o {name}\n.tran 1u", name)["i(v1)"]) == pytest.approx(ma / 1e3, rel=0.15, abs=2e-6)


@table("OPEN")
def test_open_collector_comparator(name):
    micro, *_, low, high = ics.OPEN[name]
    net = (f"V1 v 0 5\nV2 i 0 PULSE(1.9 2.1 {{d}} 1n 1n {{w}} 1)\nV3 r 0 2\nX1 i r v 0 o {name}\nR1 v o 5k\n.tran 0 {{t}} 0 {{s}}")
    found = run(net.format(d=5e-6 * micro, w=10e-6 * micro, t=30e-6 * micro, s=20e-9 * micro), name)["v(o)"]
    assert at(found, 4e-6 * micro) < 0.5 and at(found, 14e-6 * micro) > 4.5 and last(found) < 0.5
    assert falling(found, 2.5)[-1] - 15e-6 * micro == pytest.approx(micro * 1e-6, rel=0.6)


@table("PUSH")
def test_push_pull_comparator(name):
    nano, _, hysteresis, *_ = ics.PUSH[name]
    unit = nano * 1e-9
    found = run(f"V1 v 0 5\nV2 i 0 PULSE(1.9 2.1 {5 * unit} {unit / 50} {unit / 50} {10 * unit} 1)\nV3 r 0 2\nX1 i r v 0 o {name}\n.tran 0 {30 * unit} 0 {unit / 50}", name)["v(o)"]
    assert at(found, 4 * unit) < 0.1 and at(found, 14 * unit) > 4.8 and last(found) < 0.1
    assert crossings(found, 2.5)[-1] - 5 * unit == pytest.approx(unit, rel=0.5)


@table("SENSE")
def test_shunt_amplifier(name):
    gain, khz, low, high, a, b, _ = ics.SENSE[name]
    supply = min(b, max(a, 5))
    at_input = min(high, max(low, 12))
    found = run(f"V1 v 0 {supply}\nV2 s 0 {at_input}\nV3 p s DC {2 / gain} AC 1\nX1 p s v 0 o {name}\n.tran 1u", name)
    assert last(found["v(o)"]) == pytest.approx(2, rel=0.01)
    found = run(f"V1 v 0 {supply}\nV2 s 0 {at_input}\nV3 p s DC {2 / gain} AC 1\nX1 p s v 0 o {name}\n.ac lin 3 {khz / 2}k {khz * 1.5}k", name)
    assert np.abs(found["v(o)"].y)[1] == pytest.approx(gain / 2**0.5, rel=0.1)


def test_shunts_inside_and_current_outputs():
    for name, gain in ics.INA250.items():
        found = run(f"V1 v 0 12\nV2 p 0 12\nI1 n 0 2\nV3 r 0 1\nX1 p n v 0 r o {name}\n.tran 1u", name)
        assert last(found["v(o)"]) == pytest.approx(1 + 2 * gain, rel=0.01) and 12 - last(found["v(n)"]) == pytest.approx(4e-3, rel=0.01)
    for name in ics.ZXCT:
        found = run(f"V1 p 0 12\nV2 p n 0.1\nX1 p n o {name}\nR1 o 0 1k\n.tran 1u", name)
        assert last(found["v(o)"]) == pytest.approx(1, rel=0.01)


@pytest.mark.parametrize("name", [a + b for a in ("MAX811", "MAX812", "ADM811") for b in ics.RESETS])
def test_reset_chip_with_button(logic_sim, name):
    level, high = ics.RESETS[name[-1]], name.startswith("MAX812")
    found = run(f"V1 v 0 PWL(0 0 1m {level - 0.05} 5m {level - 0.05} 5.1m 5)\nS1 m 0 x 0 SW\n.model SW SW(Ron=10 Roff=1G Vt=0.5)\n"
                f"V2 x 0 PULSE(0 1 15m 1u 1u 1m 1)\nX1 0 r m v {name} Tdel=2m\n.tran 0 25m 0 20u", name)["v(r)"]
    active = [(at(found, t) > 2.3) == high for t in (4e-3, 6e-3, 10e-3, 15.5e-3, 17e-3, 24e-3)]
    assert active == [True, True, False, True, True, False]


@table("DETECT")
def test_voltage_detector(logic_sim, name):
    level = ics.DETECT[name]
    found = run(f"V1 v 0 PWL(0 2 10m 6)\nV2 p 0 5\nR1 p r 10k\nX1 0 r v {name}\n.tran 0 10m 0 5u", name)
    assert at(found["v(v)"], crossings(found["v(r)"], 2.5)[0]) == pytest.approx(level, rel=0.03)


@table("POTS")
def test_digital_potentiometer(name):
    ohms, steps, wiper = ics.POTS[name]
    for code in (0, steps // 4, steps):
        found = run(f"V1 a 0 1\nX1 a w 0 {name} Code={code}\n.tran 1u", name)
        assert last(found["v(w)"]) == pytest.approx(code / steps, abs=1e-4) and -1 / last(found["i(v1)"]) == pytest.approx(ohms, rel=1e-3)
    assert last(run(f"I1 0 w 1m\nX1 a w 0 {name} Code=0\nR1 a 0 1G\n.tran 1u", name)["v(w)"]) == pytest.approx(wiper / 1e3, rel=0.01)


@table("TCAMP")
def test_thermocouple_amplifier(name):
    """With the thermocouple of the library at 200 degrees."""
    _, per_degree, kind, *_ = ics.TCAMP[name]
    order = library().parts[f"TC_{kind}"]
    text = library().models_for([order.value])
    assert f".subckt {order.value}" in text
    found = run(f"V1 v 0 12\nV2 0 n 5\nR1 p 0 1\nR2 m 0 1\nX1 p m v n 0 o {name}\n.temp 25\n.tran 1m", name)
    assert last(found["v(o)"]) == pytest.approx(25 * per_degree / 1e3, rel=0.01)
    microvolts = {"J": 51.7, "K": 40.7}[kind]
    hot = run(f"V1 v 0 12\nV2 0 n 5\nV3 p 0 {100 * microvolts}u\nR2 m 0 1\nX1 p m v n 0 o {name}\n.temp 25\n.tran 1m", name)
    assert last(hot["v(o)"]) == pytest.approx(125 * per_degree / 1e3, rel=0.02 if name not in ("AD8496", "AD8497") else 0.08)


@table("LOOPS")
def test_loop_transmitter_and_receiver(name):
    """A sensor at the one end, and the voltage at the other."""
    for volts, out in ((1, 0), (5, 5)):
        found = run(f"V1 p 0 24\nV2 q 0 15\nV3 0 n 15\nB1 s g V={volts * 40}u*25k\nR1 s i 25k\nX1 p g i r io {name}\nR2 r g 10k\n"
                    f"X2 io 0 m ref q n 0 o RCV420\nR3 m 0 1Meg\n.tran 1m", name, "RCV420")
        assert -last(found["i(v1)"]) == pytest.approx(volts * 4e-3, rel=0.01)
        assert last(found["v(r)"]) - last(found["v(g)"]) == pytest.approx(ics.LOOPS[name], rel=0.01)
        assert last(found["v(o)"]) == pytest.approx(out, abs=0.05)


@pytest.mark.parametrize("name", ["AD536", "AD637"])
def test_true_rms(name):
    for source, rms in (("SIN(0 2 1k)", 2**0.5), ("PULSE(-1 1 0 1u 1u 0.5m 1m)", 1), ("PULSE(0 2 0 1u 1u 0.25m 1m)", 1)):
        found = run(f"V1 p 0 15\nV2 0 n 15\nV3 i 0 {source}\nX1 i c o p 0 n {name}\nC1 c p 1u\n.tran 0 200m 0 10u", name)
        assert mean(found["v(o)"], 180e-3) == pytest.approx(rms, rel=0.02)


def test_current_controlled_amplifiers():
    found = run("V1 p 0 15\nV2 0 n 15\nV3 i 0 10m\nI1 0 b 1m\nX1 i 0 b p n o CA3080\nR1 o 0 1k\n.tran 1u", "CA3080")
    assert last(found["v(o)"]) == pytest.approx(np.tanh(10 / 51.7), rel=0.02)
    for decibels in (0, 20, -6):
        found = run(f"V1 p 0 15\nV2 0 n 15\nV3 i 0 1\nR1 i a 10k\nV4 c 0 {-decibels * 33e-3}\nX1 a c b p 0 n SSM2164\nX2 0 b p n o TL072\nR2 b o 10k\nC1 b o 100p\n.tran 1u 1m", "SSM2164", "TL072")
        assert last(found["v(o)"]) == pytest.approx(10 ** (decibels / 20), rel=0.02)
        found = run(f"V1 p 0 15\nV2 0 n 15\nV3 i 0 1\nR1 i a 10k\nV4 c 0 {decibels * 6.1e-3}\nX1 a c 0 b p 0 n THAT2181\nX2 0 b p n o TL072\nR2 b o 10k\nC1 b o 100p\n.tran 1u 1m", "THAT2181", "TL072")
        assert last(found["v(o)"]) == pytest.approx(10 ** (decibels / 20), rel=0.02)


def test_norton_amplifier():
    """Inverting, gain 10: the output rests where the currents are the same."""
    found = run("V1 v 0 15\nR1 v p 2Meg\nR2 o m 1Meg\nV2 i 0 SIN(0 0.2 1k)\nC1 i j 1u\nR3 j m 100k\nX1 p m v 0 o LM3900\n.tran 0 20m 0 5u", "LM3900")["v(o)"]
    assert mean(found, 10e-3) == pytest.approx(7.5, abs=0.5) and tone(found, 1e3, 10e-3) == pytest.approx(2, rel=0.03)


def test_logarithm():
    for amps, volts in ((1e-3, 3), (1e-6, 0), (1e-8, -2)):
        found = run(f"V1 p 0 15\nV2 0 n 15\nI1 0 a {amps}\nI2 0 b 1u\nX1 a b p n 0 o LOG101\n.tran 1m", "LOG101")
        assert last(found["v(o)"]) == pytest.approx(volts, abs=0.02)


def harmonics(signal, f, start):
    return tone(signal, 3 * f, start) / tone(signal, f, start)


def test_function_generators(logic_sim):
    """1 kHz of sine, triangle and square, the second frequency, and a frequency that is swept."""
    net = ("V1 v 0 12\nR1 t1 0 10k\nR2 t2 0 20k\nC1 c1 c2 100n\n{}\nV2 f 0 {}\nR4 m b 10k\nC2 b 0 1u IC=6\nR5 v s 10k\n"
           "X1 v 0 c1 c2 t1 t2 f m o s b w1 w2 XR2206\n.tran 0 12m 2m 2u")
    sine = run(net.format("R3 w1 w2 200", 5), "XR2206")
    f = 1 / np.diff(crossings(sine["v(s)"], 6)).mean()
    assert f == pytest.approx(1000, rel=0.01)
    assert tone(sine["v(o)"], f, 2e-3) == pytest.approx(0.6, rel=0.05) and harmonics(sine["v(o)"], f, 2e-3) < 0.02
    triangle = run(net.format("R3 w1 w2 1G", 5), "XR2206")["v(o)"]
    assert harmonics(triangle, f, 2e-3) == pytest.approx(1 / 9, rel=0.1)
    slow = run(net.format("R3 w1 w2 200", 0), "XR2206")
    assert 1 / np.diff(crossings(slow["v(s)"], 6)).mean() == pytest.approx(500, rel=0.01)
    found = run("V1 p 0 10\nV2 0 n 10\nR1 p a 10k\nR2 p b 10k\nC1 t n 33n\nR3 p s 10k\nX1 p n m m a b t s tr si ICL8038\n.tran 0 12m 2m 2u", "ICL8038")
    f = 1 / np.diff(crossings(found["v(s)"], 0)).mean()
    assert f == pytest.approx(1000, rel=0.02)
    assert tone(found["v(si)"], f, 2e-3) == pytest.approx(2.2, rel=0.05) and harmonics(found["v(si)"], f, 2e-3) < 0.03
    assert np.ptp(found["v(tr)"].y) == pytest.approx(6.67, rel=0.03)


def test_voltage_to_frequency(logic_sim):
    for volts in (1, 5):
        found = run(f"V1 v 0 15\nV2 i 0 {volts}\nR1 r 0 10k\nC1 a b 1n\nR2 v o 5k\nX1 o 0 r i 0 a b v AD654\n.tran 0 {2 / volts}m 0 {0.2 / volts}u", "AD654")
        assert 1 / np.diff(crossings(found["v(o)"], 7)).mean() == pytest.approx(volts * 1e4, rel=0.02)


@pytest.mark.parametrize("name", ["ICM7555", "TS555", "ILC555"])
def test_timer(logic_sim, name):
    found = run(f"V1 v 0 5\nR1 v d 10k\nR2 d c 10k\nC1 c 0 10n\nX1 0 c o v cv c d v {name}\n.tran 0 3m 0 1u", name)["v(o)"]
    assert 1 / np.diff(crossings(found, 2.5)[1:]).mean() == pytest.approx(1.44 / 30e3 / 10e-9, rel=0.03)
