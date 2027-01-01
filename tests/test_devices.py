# ruff: noqa: E501 - netlists are easier to read in long lines
"""The parts of devices.lib do what their descriptions say."""

import json
import re
import subprocess
import sys
from pathlib import Path

import numpy as np
import pytest
from test_chips import at, crossings, mean
from test_library import run
from test_rf import tone

from simplespice.library import library

ROOT = Path(__file__).parents[1]
FILE = ROOT / "src/simplespice/library/devices.lib"
NAMES = set(re.findall(r"^\.subckt (\S+)", FILE.read_text(encoding="utf-8"), re.M))
PARTS = [p for p in library().parts.values() if p.value in NAMES]


def tables(name):
    """A table of the generator, so that the tests need no copy of it."""
    code = f"import sys, json; sys.path.insert(0, 'tools'); import make_devices as m; print(json.dumps(m.{name}))"
    done = subprocess.run([sys.executable, "-c", code], cwd=ROOT, check=True, capture_output=True)
    return json.loads(done.stdout)


def of(kind):
    return pytest.mark.parametrize("part", [p for p in PARTS if p.kind == kind], ids=lambda p: p.id)


def falling(signal, level):
    """Times when the signal goes down through a level."""
    k = np.flatnonzero((signal.y[:-1] >= level) & (signal.y[1:] < level))
    return signal.t[k]


def last(signal):
    return float(signal.y[-1])


def test_every_part_is_in_the_catalogue():
    assert {n for n in NAMES if not n.startswith("SSP_")} == {p.value for p in PARTS}
    assert len(PARTS) == 297


def test_the_file_is_up_to_date():
    code = ("import sys; sys.path.insert(0, 'tools'); import make_devices as m; "
            "sys.exit(m.text() != m.LIB.read_text(encoding='utf-8'))")
    assert subprocess.run([sys.executable, "-c", code], cwd=ROOT, check=False).returncode == 0


@of("Solar panel")
def test_solar_panel(part):
    """Open, shorted, and the most power in between."""
    found = run(f"X1 p 0 {part.value}\nV1 p 0 PWL(0 0 1 {1.1 * part.specs['Voc']})\n.tran 0 1 0 2m", part.value)
    volts, amps = found["v(p)"].y, found["i(v1)"].y
    assert amps[0] == pytest.approx(part.specs["Isc"], rel=0.02)
    assert np.interp(0, -amps, volts) == pytest.approx(part.specs["Voc"], rel=0.02)
    assert (volts * amps).max() == pytest.approx(part.specs["Pmax"], rel=0.07)


@pytest.mark.parametrize("name, full, half", [("LIION_CELL", 4.2, 3.81), ("LIFEPO4_CELL", 3.45, 3.3),
                                              ("LEAD_CELL", 12.75, 12.3), ("NIMH_CELL", 1.41, 1.28)])
def test_cell_runs_empty(name, full, half):
    """1 Ah with 1 A: an hour, here one second."""
    found = run(f"X1 p 0 s {name} Cap=1 SoC=100 Ri=1m Speed=3600\nI1 p 0 1\n.tran 0 1.1 0 1m", name)
    assert at(found["v(p)"], 0.001) == pytest.approx(full, rel=0.03)
    assert at(found["v(p)"], 0.5) == pytest.approx(half, rel=0.03)
    assert at(found["v(s)"], 0.5) == pytest.approx(0.5, abs=0.01) and at(found["v(s)"], 1.05) < 0.001
    assert at(found["v(p)"], 1.05) < 0.4 * full
    charged = run(f"X1 p 0 s {name} Cap=1 SoC=10 Speed=3600\nI1 0 p 1\n.tran 0 0.5 0 1m", name)
    assert last(charged["v(s)"]) == pytest.approx(0.6, abs=0.01)


CHARGE = {"TP4056": "X1 0 r 0 v b d c v TP4056", "LTC4054": "X1 c 0 b v r LTC4054", "TP4054": "X1 c 0 b v r TP4054",
          "MCP73832_4V2": "X1 c 0 b v r MCP73832_4V2", "MCP73831_4V2": "X1 c 0 b v r MCP73831_4V2",
          "CHARGER": "X1 v 0 b r c d CHARGER"}


@pytest.mark.parametrize("name", CHARGE)
def test_charger(name):
    """A tenth of the current while the cell is low, then all of it, then 4.2 V, and the end."""
    k = 1200 if name == "TP4056" else 1000
    found = run(f"V1 v 0 5\nR1 r 0 {k / 0.5}\nC1 b 0 10m IC=2.6\nR2 v c 10k\nR3 v d 10k\n{CHARGE[name]}\n"
                ".tran 0 150m 0 50u uic", name)
    b = found["v(b)"]
    assert (at(b, 20e-3) - at(b, 10e-3)) / 10e-3 * 10e-3 == pytest.approx(0.05, rel=0.05)
    up = float(np.interp(3.2, b.y, b.t))
    assert (at(b, up + 5e-3) - at(b, up)) / 5e-3 * 10e-3 == pytest.approx(0.5, rel=0.05)
    assert last(b) == pytest.approx(4.2, abs=0.01)
    assert at(found["v(c)"], up) < 0.1 and last(found["v(c)"]) > 4.5
    if name in ("TP4056", "CHARGER"):
        assert at(found["v(d)"], up) > 4.5 and last(found["v(d)"]) < 0.1
    assert abs(last(found["i(v1)"])) < 2e-3


def test_cell_protection():
    """DW01A with FS8205A: full, empty, and a load that takes too much."""
    net = ("X1 od cs oc td b 0 DW01A\nX2 0 od d oc m FS8205A\nR1 cs m 1k\nC1 b 0 100n\n")
    full = run(net + "V1 b 0 PWL(0 3.7 0.1 3.7 0.11 4.35 0.4 4.35 0.41 4.05)\nR2 b m 1k\n.tran 0 0.6 0 0.2m", "DW01A", "FS8205A")
    assert at(full["v(oc)"], 0.05) > 3.6 and at(full["v(oc)"], 0.15) > 4 and at(full["v(oc)"], 0.3) < 0.1
    assert last(full["v(oc)"]) > 4
    low = run(net + "V1 b 0 PWL(0 3.7 0.1 3.7 0.11 2.3 0.4 2.3 0.41 3.2)\nR2 b m 1k\n.tran 0 0.6 0 0.2m", "DW01A", "FS8205A")
    assert at(low["v(od)"], 0.05) > 3.6 and at(low["v(od)"], 0.13) > 2 and at(low["v(od)"], 0.3) < 0.1
    over = run(net + "V1 b 0 3.7\nI1 b m PWL(0 1 10m 1 10.1m 6)\nD1 m b DX\n.model DX D\n.tran 0 40m 0 20u", "DW01A", "FS8205A")
    assert at(over["v(od)"], 9e-3) > 3.6 and at(over["v(od)"], 15e-3) > 3.6 and last(over["v(od)"]) < 0.1


def test_double_mosfet():
    found = run("V1 g 0 4.5\nI1 0 d 3\nX1 0 g d 0 s2 FS8205A\nR1 s2 0 1Meg\n.tran 1u", "FS8205A")
    assert last(found["v(d)"]) / 3 == pytest.approx(0.021, rel=0.25)


@of("Current regulator diode")
def test_current_regulator(part):
    amps, vk, high = part.specs["Ireg"], part.specs["Vk"], part.specs["VR"]
    found = run(f"V1 a 0 PWL(0 0 1 {high})\nX1 a 0 {part.value}\n.tran 0 1 0 0.5m", part.value)
    current = -found["i(v1)"].y
    assert last(found["i(v1)"]) == pytest.approx(-amps, rel=0.01)
    assert np.interp(vk, found["v(a)"].y, current) == pytest.approx(0.8 * amps, rel=0.03)


@pytest.mark.parametrize("name", ["PT4115", "AL8805", "AL8807", "ZXLD1350"])
def test_led_driver(name):
    """0.1 V at the sense resistor, half of it with half of the voltage at DIM."""
    def amps(dim):
        found = run(f"V1 v 0 24\nR1 v s 0.33\nV2 s a 0\nV3 a b 9\nL1 b w 100u\nD1 w v SS34\nX1 v 0 w s dim {name}\n{dim}\n"
                    "C1 dim 0 10p\n.tran 0 400u 0 50n", name, "SS34")
        return mean(found["i(v2)"], 200e-6)
    assert amps("") == pytest.approx(0.303, rel=0.08)
    full = {"ZXLD1350": 1.25}.get(name, 2.5)
    assert amps(f"V4 dim 0 {full / 2}") == pytest.approx(0.152, rel=0.1)
    assert amps("V4 dim 0 0") < 1e-3


@pytest.mark.parametrize("name, ref, f", [("MT3608", 0.6, 1.2e6), ("SX1308", 0.6, 1.2e6), ("XL6009", 1.25, 400e3)])
def test_step_up(logic_sim, name, ref, f):
    found = run(f"V1 v 0 5\nL1 v w {10e-6 if f > 1e6 else 33e-6}\nD1 w o SS34\nC1 o 0 22u IC=4.7\nR1 o fb {(12 / ref - 1) * 10e3}\n"
                f"R2 fb 0 10k\nR3 o 0 60\nX1 v w 0 fb en {name}\n.tran 0 4m 0 200n uic", name, "SS34")
    assert mean(found["v(o)"], 3.5e-3) == pytest.approx(12, rel=0.03)


def test_half_bridge_oscillator(logic_sim):
    found = run("V1 v 0 14\nR1 rt ct 15k\nC1 ct 0 1n\nX1 v rt ct 0 lo vs ho vb IR2153\nV2 vb vs 14\nR2 vs 0 1\n"
                ".tran 0 400u 0 100n", "IR2153")
    low, high = found["v(lo)"], found["v(ho)"]
    f = 1 / np.diff(crossings(low, 7)).mean()
    assert f == pytest.approx(1 / (1.4 * 15075 * 1e-9), rel=0.03)
    both = np.interp(low.t, high.t, high.y)
    assert not np.any((low.y > 3) & (both > 3))
    assert np.mean(low.y[low.t > 1e-4] > 7) > 0.3 and np.mean(both[low.t > 1e-4] > 7) > 0.3


@pytest.mark.parametrize("name", ["TL594", "KA7500B"])
def test_pwm_controller_oscillates(logic_sim, name):
    found = run(f"V1 v 0 15\nR1 rt 0 10k\nC1 ct 0 1n\nX1 0 0 0 0 ct rt 0 v e1 0 v v 0 ref 0 0 {name}\nR2 e1 0 1k\n"
                ".tran 0 300u 0 200n", name)
    assert last(found["v(ref)"]) == pytest.approx(5, abs=0.1)
    assert 1 / np.diff(crossings(found["v(ct)"], 1.5)).mean() == pytest.approx(1.1 / 1e-5, rel=0.12)


AUDIO = tables("AUDIO")


@pytest.mark.parametrize("name", AUDIO)
def test_power_amplifier(name):
    """A gain of 22 at 1 kHz into 8 ohm, and no more than the supply allows."""
    amps, drop, supply = AUDIO[name][3], AUDIO[name][4], AUDIO[name][6]
    half = float(supply.split()[1]) / 2 * 0.8
    net = ("V1 p 0 {h}\nV2 0 n {h}\nV3 i 0 SIN(0 {a} 1k)\nX1 i f p n o " + name + "\nR1 o f 21k\nR2 f 0 1k\nR3 o 0 8\n"
           ".tran 0 3m 0 2u")
    found = run(net.format(h=half, a=0.1), name)["v(o)"]
    assert tone(found, 1e3, 1e-3) == pytest.approx(2.2, rel=0.01)
    clipped = run(net.format(h=half, a=5), name)["v(o)"]
    assert clipped.y.max() == pytest.approx(min(half - drop, amps * 8), abs=1)


@pytest.mark.parametrize("name, gain, net", [
    ("LM380", 50, "X1 i 0 v 0 o LM380"), ("LM384", 50, "X1 i 0 v 0 o LM384"),
    ("TDA2822M", 89, "X1 i 0 0 0 v 0 o o2 TDA2822M\nR9 o2 0 1k")])
def test_amplifier_with_fixed_gain(name, gain, net):
    volts = 6 if name[0] == "T" else 18
    found = run(f"V1 v 0 {volts}\nV2 i 0 SIN(0 10m 1k)\n{net}\nC1 o s 10m IC={volts / 2}\nR1 s 0 8\n.tran 0 5m 0 5u uic", name)
    assert tone(found["v(s)"], 1e3, 2e-3) == pytest.approx(gain * 0.01, rel=0.06)
    assert mean(found["v(o)"], 2e-3) == pytest.approx(volts / 2, rel=0.03)


@pytest.mark.parametrize("name, gain, net", [
    ("TDA7052", 89, "X1 i 0 v 0 p n TDA7052"), ("PAM8403", 16, "C1 i l 10u\nX1 l l2 sd v 0 p n p2 n2 PAM8403"),
    ("TPA2005D1", 2, "C1 i j 10u\nR7 j a 150k\nR8 b k 150k\nC2 k 0 10u\nX1 a b sd v 0 p n TPA2005D1")])
def test_bridge_amplifier(name, gain, net):
    found = run(f"V1 v 0 5\nV2 i 0 SIN(0 20m 1k)\n{net}\nR1 p n 8\nB1 d 0 V=V(p,n)\n.tran 0 5m 0 5u", name)
    assert tone(found["v(d)"], 1e3, 2e-3) == pytest.approx(gain * 0.02, rel=0.08)
    assert mean(found["v(p)"], 2e-3) == pytest.approx(2.5, rel=0.03)
    loud = run(f"V1 v 0 5\nV2 i 0 SIN(0 3 1k)\n{net}\nR1 p n 8\nB1 d 0 V=V(p,n)\n.tran 0 5m 0 5u", name)["v(d)"]
    assert 3.3 < loud.y.max() < 5


def test_class_d_takes_little_current():
    """Half of the output voltage: class AB loses half of the power, class D little."""
    def supply(name, net):
        found = run(f"V1 v 0 5\n{net}\nR1 p n 8\n.tran 0 5m 0 5u", name)
        return -mean(found["i(v1)"], 2e-3), mean(found["v(p)"], 2e-3) - mean(found["v(n)"], 2e-3)
    linear, volts = supply("TDA7052", "V2 i 0 22.5m\nX1 i 0 v 0 p n TDA7052")
    switched, volts2 = supply("PAM8403", "V2 l 0 2.63\nX1 l l2 sd v 0 p n p2 n2 PAM8403")
    assert volts == pytest.approx(volts2, rel=0.1)
    assert linear > 0.22 and switched < 0.14


ISOLATORS = tables("ISOLATORS")


@pytest.mark.parametrize("name", ISOLATORS)
def test_isolator(logic_sim, name):
    """Each channel goes its way, across 100 V, and an output shows its level while the input has no supply."""
    fwd, rev, delay, high, _ = ISOLATORS[name]
    total = fwd + rev
    one = " ".join(f"a{k}" for k in range(total))
    two = " ".join(f"b{k}" for k in range(total))
    pulse = "PULSE(0 5 100n 1n 1n 200n 400n)"
    drive = "\n".join(f"Vd{k} a{k} 0 {pulse}" if k < fwd else f"Vd{k} b{k} g2 {pulse}" for k in range(total))
    net = f"V1 v1 0 {{}}\nV2 v2 g2 {{}}\nV3 g2 0 100\n{drive}\nX1 v1 {one} 0 v2 {two} g2 {name}\n.tran 0 800n 0 1n"
    found = run(net.format(5, 5), name)
    for k in range(total):
        out = found[f"v(b{k})"] if k < fwd else found[f"v(a{k})"]
        base = 100 if k < fwd else 0
        assert at(out, 50e-9) == pytest.approx(base, abs=0.1) and at(out, 250e-9) == pytest.approx(base + 5, abs=0.1)
        assert crossings(out, base + 2.5)[0] - 100.5e-9 == pytest.approx(delay * 1e-9, abs=4e-9)
    dead = run(net.format(0, 5), name)
    assert at(dead["v(b0)"], 50e-9) == pytest.approx(105 if high else 100, abs=0.1)


@pytest.mark.parametrize("name", ["ADUM1250", "ISO1540"])
def test_i2c_isolator(logic_sim, name):
    """Both directions, and it lets go again."""
    net = (f"V1 v1 0 3.3\nV2 v2 0 5\nR1 v1 a 2k\nR2 v2 b 2k\nR3 v1 c 2k\nR4 v2 d 2k\nX1 v1 a c 0 v2 b d 0 {name}\n"
           "C1 a 0 20p\nC2 b 0 20p\nC3 c 0 20p\nC4 d 0 20p\nS1 a 0 x 0 SW\nS2 d 0 y 0 SW\n.model SW SW(Ron=10 Roff=1G Vt=0.5)\n"
           "V3 x 0 PULSE(0 1 1u 1n 1n 2u 10u)\nV4 y 0 PULSE(0 1 1u 1n 1n 2u 10u)\n.tran 0 6u 0 5n")
    found = run(net, name)
    assert at(found["v(b)"], 2.5e-6) < 0.4 and at(found["v(c)"], 2.5e-6) == pytest.approx(0.75, abs=0.1)
    for node, volts in (("a", 3.3), ("b", 5), ("c", 3.3), ("d", 5)):
        assert at(found[f"v({node})"], 0.9e-6) > 0.95 * volts and at(found[f"v({node})"], 5.5e-6) > 0.95 * volts


@pytest.mark.parametrize("name, bits", [("TXS0102", 2), ("TXS0104E", 4), ("TXS0108E", 8)])
def test_level_shifter(logic_sim, name, bits):
    a = " ".join(f"a{k}" for k in range(1, bits + 1))
    b = " ".join(f"b{k}" for k in range(1, bits + 1))
    net = (f"V1 v1 0 3.3\nV2 v2 0 5\nX1 v1 {a} v1 v2 {b} 0 {name}\nV3 x 0 PULSE(0 1 1u 1n 1n 2u 10u)\n"
           f"S1 a1 0 x 0 SW\nS2 b{bits} 0 x 0 SW\n.model SW SW(Ron=10 Roff=1G Vt=0.5)\n.tran 0 6u 0 5n")
    found = run(net, name)
    assert at(found["v(b1)"], 2.5e-6) < 0.3 and at(found[f"v(a{bits})"], 2.5e-6) < 0.3
    for t in (0.9e-6, 5.5e-6):
        assert at(found["v(b1)"], t) > 4.8 and at(found[f"v(a{bits})"], t) > 3.1


def test_i2c_level_shifter():
    net = ("V1 v1 0 1.8\nV2 v2 0 5\nR0 v2 en 200k\nR1 v1 a 2k\nR2 v2 b 2k\nR3 v1 c 2k\nR4 v2 d 2k\nX1 v1 a c 0 en b d en PCA9306\n"
           "S1 a 0 x 0 SW\nS2 d 0 x 0 SW\n.model SW SW(Ron=10 Roff=1G Vt=0.5)\nV3 x 0 PULSE(0 1 1u 1n 1n 2u 10u)\n.tran 0 6u 0 5n")
    found = run(net, "PCA9306")
    assert at(found["v(b)"], 2.5e-6) < 0.3 and at(found["v(c)"], 2.5e-6) < 0.3
    assert at(found["v(b)"], 0.9e-6) > 4.8 and at(found["v(a)"], 0.9e-6) == pytest.approx(1.8, abs=0.1)


RS485 = tables("RS485")


@pytest.mark.parametrize("name", RS485)
def test_rs485(logic_sim, name):
    supply, _, td, tr, rise, *_ = RS485[name]
    volts = 3.3 if supply.startswith("3") else 5
    half = 5 * (td + tr + rise) * 1e-9
    net = (f"V1 v 0 {volts}\nV2 d 0 PULSE(0 {volts} {half} 1n 1n {half} {2 * half})\nX1 r 0 v d a b v 0 {name}\nR1 a b 54\n"
           f"X2 r2 0 0 0 a b v 0 {name}\nX3 r3 0 0 0 p q v 0 {name}\nB1 x 0 V=V(a,b)\n.tran 0 {2 * half} 0 {half / 400}")
    found = run(net, name)
    assert at(found["v(x)"], 0.9 * half) < -1.5 and at(found["v(x)"], 1.9 * half) > 1.5
    assert at(found["v(r2)"], 0.9 * half) < 0.3 and at(found["v(r2)"], 1.9 * half) > volts - 0.3
    delay = crossings(found["v(x)"], 0)[-1] - half
    assert delay == pytest.approx((td + rise / 2) * 1e-9, rel=0.35, abs=5e-9)


@pytest.mark.parametrize("name", ["MAX488", "MAX490"])
def test_rs422(logic_sim, name):
    found = run(f"V1 v 0 5\nV2 d 0 PULSE(0 5 10u 1n 1n 10u 20u)\nX1 r d y z y z v 0 {name}\nR1 y z 100\n.tran 0 20u 0 50n", name)
    assert at(found["v(r)"], 9e-6) < 0.3 and at(found["v(r)"], 19e-6) > 4.7


CAN = tables("CAN")


@pytest.mark.parametrize("name", CAN)
def test_can(logic_sim, name):
    form, supply, *_ = CAN[name]
    volts, logic = (3.3 if supply[0] == "3" else 5), (3.3 if form in ("vio", "old3") else 5)

    def parts(number, txd, rxd, off):
        if form.startswith("old"):
            return f"X{number} {txd} {rxd} {off} h l ref{number} v 0 {name}"
        return f"X{number} {txd} {rxd} {off} h l v 0{' io' if form == 'vio' else ''} {name}"
    net = (f"V1 v 0 {volts}\nV2 io 0 {logic}\nV3 d 0 PULSE({logic} 0 1u 1n 1n 2u 10u)\n{parts(1, 'd', 'r', 'off')}\n"
           f"{parts(2, 'io', 'r2', '0')}\nR1 h l 60\nB1 x 0 V=V(h,l)\nV4 off 0 {{}}\n.tran 0 5u 0 5n")
    found = run(net.format(0), name)
    assert abs(at(found["v(x)"], 0.9e-6)) < 0.05 and 1.5 < at(found["v(x)"], 2.9e-6) < 3
    assert at(found["v(r2)"], 0.9e-6) > logic - 0.3 and at(found["v(r2)"], 2.9e-6) < 0.3
    assert at(found["v(r2)"], 4.9e-6) > logic - 0.3
    silent = run(net.format(logic), name)
    assert abs(at(silent["v(x)"], 2.9e-6)) < 0.1


@pytest.mark.parametrize("name", ["TJA1020", "MCP2003", "TLIN1029"])
def test_lin(logic_sim, name):
    found = run(f"V1 s 0 12\nV2 t 0 PULSE(5 0 50u 1n 1n 100u 1)\nV3 v 0 5\nR1 s l 1k\nR2 v r 5k\nR3 v r2 5k\n"
                f"X1 r v t l s 0 {name}\nX2 r2 v v l s 0 {name}\n.tran 0 250u 0 0.2u", name)
    assert at(found["v(l)"], 40e-6) > 11 and at(found["v(l)"], 140e-6) < 1.5 and last(found["v(l)"]) > 11
    assert at(found["v(r2)"], 40e-6) > 4.8 and at(found["v(r2)"], 140e-6) < 0.5 and last(found["v(r2)"]) > 4.8


@pytest.mark.parametrize("name", ["MAX202", "SP232", "ICL232", "ST232"])
def test_rs232(logic_sim, name):
    found = run(f"V1 v 0 5\nV2 t 0 PULSE(0 5 50u 1n 1n 50u 100u)\nX1 v 0 p n t o t2 o2 o r r3 r4 {name}\nR1 o 0 5k\n"
                ".tran 0 100u 0 0.1u", name)
    assert at(found["v(o)"], 45e-6) > 5 and at(found["v(o)"], 95e-6) < -5
    assert at(found["v(r)"], 45e-6) < 0.4 and at(found["v(r)"], 95e-6) > 4.6


def test_rs232_gates(logic_sim):
    drive = ("V1 p 0 12\nV2 0 n 12\nV3 a 0 PULSE(0 5 5u 1n 1n 5u 10u)\nV4 b 0 5\nX1 a a b a 0 a b o1 o2 o3 o4 p 0 n MC1488\n"
             "R1 o1 0 3k\nR2 o2 0 3k\nR3 o3 0 3k\nR4 o4 0 3k\n.tran 0 10u 0 20n")
    found = run(drive, "MC1488")
    for out, late in (("o1", -1), ("o2", -1), ("o3", 1), ("o4", -1)):
        assert at(found[f"v({out})"], 4.5e-6) > 7 and late * at(found[f"v({out})"], 9.5e-6) > 7
    for name, low, high in (("MC1489", 0.75, 1.25), ("MC1489A", 0.85, 1.85)):
        found = run(f"V1 v 0 5\nV2 a 0 PWL(0 -3 10m 3 20m -3)\nX1 a a a a o o2 o3 o4 v 0 {name}\n.tran 0 20m 0 5u", name)
        edges = crossings(found["v(o)"], 2.5), falling(found["v(o)"], 2.5)
        assert at(found["v(a)"], edges[1][0]) == pytest.approx(high, abs=0.1)
        assert at(found["v(a)"], edges[0][-1]) == pytest.approx(low, abs=0.1)


def test_rs422_with_four_channels(logic_sim):
    net = ("V1 v 0 5\n" + "\n".join(f"Vd{k} a{k} 0 PULSE({5 * (k % 2)} {5 - 5 * (k % 2)} 1u 1n 1n 1u 2u)\nR{k} y{k} z{k} 100"
                                     for k in range(1, 5)) +
           "\nX1 a1 a2 a3 a4 g 0 y1 z1 y2 z2 y3 z3 y4 z4 v 0 AM26C31\nX2 y1 z1 y2 z2 y3 z3 y4 z4 g v o1 o2 o3 o4 v 0 AM26C32\n"
           "V2 g 0 5\n.tran 0 2u 0 2n")
    found = run(net, "AM26C31", "AM26C32")
    for k in range(1, 5):
        odd = bool(k % 2)
        assert (at(found[f"v(o{k})"], 0.9e-6) > 4.7) == odd and (at(found[f"v(o{k})"], 1.9e-6) > 4.7) != odd
    off = run(net.replace("a4 g 0 y1", "a4 g v y1").replace("V2 g 0 5", "V2 g 0 0"), "AM26C31", "AM26C32")
    assert abs(at(off["v(y1)"], 0.9e-6) - at(off["v(z1)"], 0.9e-6)) < 0.05


AMPS = tables("AMPS")


@pytest.mark.parametrize("name", AMPS)
def test_current_sensor(name):
    mv, offset, volts, mohm, khz, _, most, both = AMPS[name]
    pins = "out filt gnd" if name.startswith(("ACS724", "ACS725")) else "out gnd"
    for amps in (0, most * 0.8, -most * 0.8 if both else 0):
        found = run(f"V1 v 0 {volts}\nI1 0 p {amps}\nX1 p 0 v {pins.replace('gnd', '0')} {name}\n.tran 1m", name)
        assert last(found["v(out)"]) == pytest.approx(offset * volts + mv / 1e3 * amps, abs=0.01 * volts)
        assert last(found["v(p)"]) == pytest.approx(amps * mohm / 1e3, abs=1e-6)
    found = run(f"V1 v 0 {volts}\nI1 0 p DC {most / 4} AC 1\nX1 p 0 v {pins.replace('gnd', '0')} {name}\n"
                f".ac lin 1 {khz}k {khz}k", name)
    assert abs(np.asarray(found["v(out)"].y)[0]) == pytest.approx(mv / 1e3 / 2**0.5, rel=0.03)


RATIO = tables("RATIO")


@pytest.mark.parametrize("name", RATIO)
def test_sensor_with_a_share_of_the_supply(name):
    k, offset, low, high, unit, volts, *_ = RATIO[name]
    var = "RH" if unit == "%" else "kPa"
    for x in (low, (low + high) / 2, high):
        out = last(run(f"V1 v 0 {volts}\nX1 v o 0 {name} {var}={x}\n.tran 10m", name)["v(o)"])
        assert out == pytest.approx(min(max(volts * (k * x + offset), 0.02), volts - 0.1), abs=0.01)


@pytest.mark.parametrize("name, kpa, mv", [("MPX2010", 10, 25), ("MPX2050", 50, 40), ("MPX2100", 100, 40), ("MPX2200", 200, 40)])
def test_pressure_bridge(name, kpa, mv):
    found = run(f"V1 v 0 10\nX1 v 0 a b {name} kPa={kpa}\n.tran 1u", name)
    assert (last(found["v(a)"]) - last(found["v(b)"])) * 1e3 == pytest.approx(mv, rel=0.01)


def test_resistive_sensors():
    def ohms(part, temperature=25, name=None):
        found = run(f"I1 0 a 1m\nX1 a 0 {part}\n.temp {temperature}\n.tran 1u", name or part.split()[0], "PT100")
        return last(found["v(a)"]) * 1e3
    for name, cold, hot in (("NI100", 100, 161.8), ("NI1000", 1000, 1618), ("CU50", 50, 71.4), ("PT500", 500, 692.5)):
        assert ohms(name, 0) == pytest.approx(cold, rel=0.002) and ohms(name, 100) == pytest.approx(hot, rel=0.003)
    for name, (k, gamma) in tables("LDRS").items():
        assert ohms(f"{name} Lux=10") == pytest.approx(k * 1e3, rel=0.02)
        assert ohms(f"{name} Lux=100") == pytest.approx(k * 1e3 / 10**gamma, rel=0.08)
    assert ohms("STRAINGAUGE") == pytest.approx(120.12)
    assert ohms("FSR402 Force=1") == pytest.approx(8.15e3, rel=0.02) and ohms("FSR402 Force=10") < 1.5e3
    found = run("V1 v 0 10\nX1 v 0 a b LOADCELL Load=1\n.tran 1u", "LOADCELL")
    assert last(found["v(a)"]) - last(found["v(b)"]) == pytest.approx(20e-3, rel=0.001)
    found = run("V1 h 0 5\nV2 a 0 1\nX1 h 0 a 0 GASSENSOR PPM=1000\n.tran 1u", "GASSENSOR")
    assert last(found["i(v1)"]) == pytest.approx(-5 / 33) and last(found["i(v2)"]) == pytest.approx(-1e-4)


def test_accelerometers():
    found = run("V1 v 0 3\nX1 v 0 x y z ADXL335 X=1 Y=-1 Z=0\nX2 w 0 p q ADXL203 X=0.5\nV2 w 0 5\n.tran 1u", "ADXL335", "ADXL203")
    for node, volts in (("x", 1.8), ("y", 1.2), ("z", 1.5), ("p", 3), ("q", 2.5)):
        assert last(found[f"v({node})"]) == pytest.approx(volts, rel=0.001)


def test_light_sensors():
    found = run("V1 v 0 5\nX1 v e TEMT6000 Lux=100\nR1 e 0 10k\nX2 v 0 o OPT101 Light=5\n.tran 1m", "TEMT6000", "OPT101")
    assert last(found["v(e)"]) == pytest.approx(0.5, rel=0.15)
    assert last(found["v(o)"]) == pytest.approx(2.2575, rel=0.005)


def test_position_sensor():
    def volts(x):
        found = run(f"V1 p 0 SIN(0 3 5k)\nX1 p 0 a c b LVDT X={x}\nR1 a c 100k\nR2 c b 100k\nR3 c 0 1\nB1 d 0 V=V(a,c)-V(c,b)\n"
                    ".tran 0 2m 0 1u", "LVDT")["v(d)"]
        return tone(found, 5e3, 1e-3)
    assert volts(0) < 0.01 and volts(0.4) == pytest.approx(0.4 * volts(1), rel=0.01) and volts(1) > 1.2


def test_sound():
    found = run("V1 v 0 5\nR1 v a 2.2k\nX1 a 0 ELECTRET\n.tran 0 5m 0 5u", "ELECTRET")["v(a)"]
    assert mean(found, 2e-3) == pytest.approx(5 - 0.3e-3 * 2200, rel=0.03)
    assert tone(found, 1e3, 2e-3) == pytest.approx(3e-6 * 0.1 * 2**0.5 * 2200, rel=0.05)
    found = run("I1 0 a AC 1\nX1 a 0 PIEZO\n.ac lin 401 3k 5k", "PIEZO")["v(a)"]
    size = np.abs(np.asarray(found.y))
    assert found.t[size.argmin()] == pytest.approx(4e3, rel=0.02) and found.t[size.argmax()] > found.t[size.argmin()]


def test_current_transformers():
    for name, ohms, volts in (("CURRENTTRAFO", 100, 1), ("SCT013_000", 22, 0.11), ("SCT013_030", 1e6, 10 / 30)):
        found = run(f"I1 0 p SIN(0 10 50)\nX1 p 0 a 0 {name}\nR1 a 0 {ohms}\n.tran 0 200m 0 50u", name)["v(a)"]
        assert tone(found, 50, 100e-3) == pytest.approx(volts, rel=0.03)
    found = run("V1 p 0 15\nV2 0 n 15\nI1 0 i 50\nX1 i 0 p n o LA55P\nR1 o 0 100\n.tran 1m", "LA55P")
    assert last(found["v(o)"]) == pytest.approx(5, rel=0.01)
    found = run("V1 v 0 5\nI1 0 i -10\nX1 i 0 v o 0 LTS25NP\n.tran 1m", "LTS25NP")
    assert last(found["v(o)"]) == pytest.approx(2.25, rel=0.002)


@of("Relay")
def test_relay(part):
    volts, ohms = part.specs["Vcoil"], part.specs["Rcoil"]
    net = f"V1 a 0 PULSE(0 {{}} 1m 10u 10u 1 2)\nX1 a 0 c nc no {part.value}\nV2 c 0 1\nR1 nc 0 100\nR2 no 0 100\n.tran 0 80m 0 20u"
    on = run(net.format(volts), part.value)
    assert at(on["v(nc)"], 0.9e-3) > 0.99 and last(on["v(no)"]) > 0.99 and last(on["v(nc)"]) < 0.01
    assert -last(on["i(v1)"]) == pytest.approx(volts / ohms, rel=0.05)
    assert last(run(net.format(volts * 0.3), part.value)["v(no)"]) < 0.01


@of("MOSFET relay")
def test_mosfet_relay(logic_sim, part):
    ohms, amps = part.specs["Ron"], part.specs["IF"]
    net = (f"I1 0 a PULSE(0 {{}} 1m 1u 1u 6m 1)\nX1 a 0 c 0 {part.value}\nV2 s 0 SIN(0 10 1k)\nR1 s c 100\nB1 r 0 V=V(c)\n"
           ".tran 0 12m 0 5u")
    found = run(net.format(2 * amps), part.value)["v(r)"]
    assert np.abs(found.y[found.t < 1e-3]).max() > 9.9
    closed = np.abs(found.y[(found.t > 5e-3) & (found.t < 6.9e-3)]).max()
    assert closed == pytest.approx(10 * ohms / (100 + ohms), rel=0.05)
    assert np.abs(found.y[found.t > 10e-3]).max() > 9.9
    weak = run(net.format(amps / 2), part.value)["v(r)"]
    assert np.abs(weak.y[(weak.t > 5e-3) & (weak.t < 6.9e-3)]).max() > 9.9


@of("Gas discharge tube")
def test_gas_discharge_tube(part):
    volts = part.specs["Vspark"]
    found = run(f"V1 s 0 PWL(0 0 1m {1.5 * volts} 2m 0)\nR1 s a 10\nX1 a 0 {part.value}\n.tran 0 2m 0 1u", part.value)["v(a)"]
    assert found.y.max() == pytest.approx(volts, rel=0.05)
    assert at(found, 1e-3) == pytest.approx(17, abs=4)
    low = run(f"V1 s 0 {0.9 * volts}\nR1 s a 10\nX1 a 0 {part.value}\n.tran 0 100u", part.value)["v(a)"]
    assert last(low) == pytest.approx(0.9 * volts, rel=1e-3)


@of("Peltier module")
def test_peltier(part):
    """At the largest current and without a difference it moves S T I - I² R / 2."""
    amps, ohms = part.specs["Imax"], part.specs["Rel"]
    found = run(f"I1 0 a {amps}\nX1 a 0 q {part.value}\n.tran 1u", part.value)
    assert last(found["v(a)"]) == pytest.approx(amps * ohms, rel=0.01)
    assert last(found["v(q)"]) == pytest.approx(0.0509 * 298.15 * amps - amps**2 * ohms / 2, rel=0.01)
    apart = run(f"R1 a 0 1Meg\nX1 a 0 q {part.value} Tc=25 Th=75\n.tran 1u", part.value)
    assert last(apart["v(a)"]) == pytest.approx(2.545, rel=0.02)


def test_switches():
    for position in (1, 4, 6):
        found = run("V1 c 0 1\nX1 c p1 p2 p3 p4 p5 p6 ROTARY6 Pos=" + str(position) + "\n" +
                    "\n".join(f"R{k} p{k} 0 1k" for k in range(1, 7)) + "\n.tran 1u", "ROTARY6")
        assert [last(found[f"v(p{k})"]) > 0.9 for k in range(1, 7)] == [k == position for k in range(1, 7)]
    found = run("V1 c 0 1\nX1 c c c c a b d e DIPSWITCH4 S2=1 S4=1\nR1 a 0 1k\nR2 b 0 1k\nR3 d 0 1k\nR4 e 0 1k\n.tran 1u", "DIPSWITCH4")
    assert [last(found[f"v({n})"]) > 0.9 for n in "abde"] == [False, True, False, True]


@pytest.mark.parametrize("name, decibels", [("LM3915", [-3 * (10 - k) for k in range(1, 11)]),
                                            ("LM3916", [-23, -13, -10, -8, -6, -4, -3, -2, -1, 0])])
def test_level_meter(name, decibels):
    leds = "\n".join(f"R{k} v l{k} 100" for k in range(1, 11))
    pins = " ".join(f"l{k}" for k in range(1, 11))
    found = run(f"V1 v 0 9\nV2 s 0 PWL(0 0 1 1.1)\nV3 h 0 1\n{leds}\nRr r 0 1.28k\nX1 {pins} s 0 h r 0 v v 0 {name}\n.tran 0 1 0 0.2m", name)
    for k, level in enumerate(decibels, 1):
        out = found[f"v(l{k})"]
        lit = out.t[out.y < 8.5][0] * 1.1
        assert lit == pytest.approx(10 ** (level / 20), rel=0.02, abs=0.005)
