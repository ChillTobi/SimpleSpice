# ruff: noqa: E501 - netlists are easier to read in long lines
"""The parts of modules.lib do what their descriptions say."""

import re
import subprocess
import sys
from pathlib import Path

import numpy as np
import pytest
from test_chips import at, crossings, mean
from test_devices import falling, last
from test_library import run

from simplespice.library import library
from simplespice.logic import translate

ROOT = Path(__file__).parents[1]
sys.path.insert(0, str(ROOT / "tools"))
import make_modules as mod  # noqa: E402

NAMES = {n for n in re.findall(r"^\.subckt (\S+)", mod.LIB.read_text(encoding="utf-8"), re.M) if not n.startswith("SSP_")}


def table(name):
    return pytest.mark.parametrize("name", getattr(mod, name))


def test_every_part_is_in_the_catalogue():
    values = {p.value for p in library().parts.values()}
    assert values >= NAMES and len(NAMES) == 467


def test_the_file_is_up_to_date():
    code = ("import sys; sys.path.insert(0, 'tools'); import make_modules as m; "
            "sys.exit(m.text() != m.LIB.read_text(encoding='utf-8'))")
    assert subprocess.run([sys.executable, "-c", code], cwd=ROOT, check=False).returncode == 0


@table("DIGITAL")
def test_transistor_with_resistors(name):
    """The current into the base with its resistors, and a load of 5 mA that is switched."""
    kind, r1, r2 = mod.DIGITAL[name]
    sign = 1 if kind == "N" else -1
    found = run(f"V1 v 0 {sign * 5}\nV2 i 0 {sign * 5}\nR1 v c 1k\nX1 c i 0 {name}\n.tran 1u", name)
    drop = 0.7
    assert -sign * last(found["i(v2)"]) == pytest.approx((5 - drop) / (r1 * 1e3), rel=0.05)
    enough = (5 - drop) / r1 - (drop / r2 if r2 else 0) > 0.15
    assert not enough or sign * last(found["v(c)"]) < 0.3
    off = run(f"V1 v 0 {sign * 5}\nV2 i 0 {sign * 0.3}\nR1 v c 1k\nX1 c i 0 {name}\n.tran 1u", name)
    assert sign * last(off["v(c)"]) > 4.9


@table("GAN")
def test_gan_transistor(name):
    """The gate charge, and the voltage while it conducts backwards."""
    volts, amps, _, start, charge, _, gate, cascode = mod.GAN[name]
    time = charge * 1e-9 / 10e-3
    found = run(f"V1 v 0 {volts / 2}\nR1 v d {2.5 * volts / amps}\n.model DX D(Is=1n N=0.5)\nI2 0 g PULSE(0 10m 10n 1p 1p 1 2)\nX1 d g 0 {name}\n"
                f"D2 g k DX\nV2 k 0 {gate + 1}\n.tran 0 {10e-9 + 2 * time} 0 {time / 200}", name)
    assert crossings(found["v(g)"], gate)[0] - 10e-9 == pytest.approx(time, rel=0.25)
    back = -last(run(f"I1 d 0 {amps / 10}\nX1 d 0 0 {name}\n.tran 1u", name)["v(d)"])
    assert 0.4 < back < 1.2 if cascode else start < back < start + 1.5


@table("ARRAYS")
def test_array(name):
    """Each transistor by itself: it amplifies, and the others stay off."""
    models, nodes = mod.ARRAYS[name], mod.pins(name).split()
    kinds = {p.value: p.kind for p in library().parts.values()}
    for k, model in enumerate(models):
        kind = kinds.get(model) or ("PNP" if model in ("LOWP", "THATP") else "NPN")
        sign = 1 if kind.startswith("N") else -1
        fet = "MOSFET" in kind
        args = " ".join(("c" if n[0] in "cd" else "b" if n[0] in "bg" else "0") if n[1] == str(k + 1) else "0" for n in nodes)
        drive = f"V2 b 0 {sign * 5}" if fet or model.startswith("DT") else f"I1 0 b {sign * 10e-6}"
        found = run(f"V1 v 0 {sign * 5}\nR1 v c 1k\n{drive}\nX1 {args} {name}\n.tran 1u", name)
        amps = (5 - sign * last(found["v(c)"])) / 1e3
        if fet or model.startswith("DT"):
            assert amps > 4.6e-3
        else:
            assert 50 < amps / 10e-6 < 700


def test_transistor_arrays_for_radio_and_mirrors():
    for name in ("LM3046", "CA3086"):
        found = run(f"V1 v 0 5\nR1 v c 1k\nI1 0 b 10u\nX1 0 0 0 0 0 0 0 0 0 0 0 b c 0 {name}\n.tran 1u", name)
        assert 50 < (5 - last(found["v(c)"])) / 1e3 / 10e-6 < 200
    for name, sign in (("BCV61", 1), ("BCV62", -1)):
        found = run(f"I1 0 b {sign * 1e-3}\nV1 c 0 {sign * 2}\nX1 c b 0 0 {name}\n.tran 1u", name)
        assert -sign * last(found["i(v1)"]) == pytest.approx(1e-3, rel=0.05)


@table("PWM")
def test_controller_like_the_uc3842(logic_sim, name):
    start, stop, half = mod.PWM[name]
    found = run(f"V1 v 0 PWL(0 0 0.5m {start + 1} 1m {start + 1} 1.5m 0)\nX1 c 0 0 t 0 g v ref {name}\nRt ref t 10k\nCt t 0 1n\nRg g 0 10k\nRr ref 0 10k\n.tran 0 1.5m 0 100n", name)
    supply, ref = found["v(v)"], found["v(ref)"]
    assert at(supply, crossings(ref, 2.5)[0]) == pytest.approx(start, abs=0.2)
    assert at(supply, falling(ref, 2.5)[-1]) == pytest.approx(stop, abs=0.2)
    edges = crossings(found["v(g)"], 4)
    edges = edges[(edges > 0.6e-3) & (edges < 0.95e-3)]
    assert 1 / np.diff(edges).mean() == pytest.approx(1.72e5 / (1 + half), rel=0.12)


def pulses(signal, level, start, end):
    """Frequency and share of the time above a level."""
    edges = crossings(signal, level)
    edges = edges[(edges > start) & (edges < end)]
    t = np.linspace(edges[0], edges[-1], 20001)
    return (len(edges) - 1) / (edges[-1] - edges[0]), float(np.mean(np.interp(t, signal.t, signal.y) > level))


@table("OFFCTRL")
def test_controller_for_the_mains(logic_sim, name):
    """It starts from the high voltage, and CS ends the pulse at a level that FB sets."""
    khz, level, start, _, _, full = mod.OFFCTRL[name]
    found = run(f"V1 h 0 300\nC1 v 0 1u\nX1 f 0 0 g v h {name}\nC2 g 0 100p\n.tran 0 6m 0 1u uic", name)
    assert at(found["v(v)"], crossings(found["v(g)"], 3)[0]) == pytest.approx(start, abs=0.3)
    unit = 1e-3 / khz
    net = (f"V1 v 0 {start + 1}\nV2 f 0 {{}}\nB1 c 0 V=V(r)\nC3 r 0 1n\nB2 0 r I=V(g)>3?{1.25 * level * 1e-9 / unit}*1:-V(r)/20\n"
           f"X1 f c 0 g v v {name}\nC2 g 0 100p\n.tran 0 {12 * unit} 0 {unit / 400}")
    for share in (1, 0.5):
        found = run(net.format(0.3 + share * (full - 0.3)), name)
        rate, on = pulses(found["v(g)"], 3, 3 * unit, 12 * unit)
        assert rate == pytest.approx(khz * 1e3, rel=0.02)
        assert on == pytest.approx(0.8 * share, abs=0.05)


@table("OFFLINE")
def test_converter_for_the_mains(logic_sim, name):
    """A coil from 300 V: the current of each pulse, with FB open and with FB pulled down."""
    khz, ohms, amps, _, start, _, full = mod.OFFLINE[name]
    unit = 1e-3 / khz
    coil = 300 * 0.3 * unit / amps
    net = (f"V1 h 0 300\nV2 v 0 {start + 1}\nL1 h d {coil}\nD1 d z DX\nV3 z h 200\nR1 h d 100k\n.model DX D(Is=1n Rs=0.1 Cjo=20p)\n{{}}\nX1 d 0 f v {name}\n.tran 0 {10 * unit} 0 {unit / 300}")
    free = run(net.format("C1 f 0 1n" if full else "R2 f 0 100k"), name)
    assert free["i(l1)"].y[free["i(l1)"].t > 4 * unit].max() == pytest.approx(amps, rel=0.12)
    stopped = run(net.format("V4 f 0 0.1" if full else "I1 0 f 1m"), name)
    assert np.abs(stopped["i(l1)"].y).max() < 0.05 * amps
    charged = run(f"V1 h 0 300\nR1 h d {20 * ohms}\nC1 v 0 200n\nX1 d 0 f v {name}\nR2 f 0 100k\n.tran 0 6m 0 2u uic", name)
    assert charged["v(v)"].y.max() == pytest.approx(start, abs=0.4)


@table("TINY")
def test_converter_that_leaves_out_pulses(logic_sim, name):
    khz, _, amps, limit, into = mod.TINY[name]
    unit = 1e-3 / khz
    net = (f"V1 h 0 300\nL1 h d {300 * 0.3 * unit / amps}\nD1 d z DX\nV3 z h 200\nR1 h d 100k\n.model DX D(Is=1n Rs=0.1 Cjo=20p)\nC1 b 0 100n IC=5.85\n{{}}\n"
           f"X1 d 0 e b {name}\n.tran 0 {20 * unit} 0 {unit / 300} uic")
    sign = "0 e" if into else "e 0"
    few, many = (run(net.format(f"I1 {sign} {share * limit}u"), name) for share in (0.7, 1.3))
    assert few["i(l1)"].y.max() == pytest.approx(amps, rel=0.15)
    rate, _ = pulses(few["i(l1)"], amps / 2, 3 * unit, 20 * unit)
    assert rate == pytest.approx(khz * 1e3, rel=0.03)
    assert many["i(l1)"].y[many["i(l1)"].t > 5 * unit].max() < 0.05 * amps
    assert last(many["v(b)"]) == pytest.approx(5.8, abs=0.2)


@table("TOP")
def test_converter_with_three_pins(logic_sim, name):
    """It starts by itself, and the current into C sets the pulse."""
    ohms, amps = mod.TOP[name]
    net = f"V1 h 0 300\nR1 h d {300 / amps * 4}\nC1 c 0 {{}}\n{{}}\nX1 d c 0 {name}\n.tran 0 {{}} 0 {{}} uic"
    found = run(net.format("1u", "", "4m", "1u"), name)
    assert found["v(c)"].y.max() == pytest.approx(5.75, abs=0.2) and found["v(d)"].y.min() < 20
    for milli, duty in ((2, 0.67), (4, 0.35), (6, 0.03)):
        found = run(net.format("10n IC=5.8", f"I1 0 c {milli}m", "400u", "50n"), name)
        rate, off = pulses(found["v(d)"], 150, 200e-6, 400e-6)
        assert rate == pytest.approx(1e5, rel=0.02) and 1 - off == pytest.approx(duty, abs=0.05)


@table("PFC")
def test_power_factor_controller(logic_sim, name):
    """The peak of the current is proportional to MULT, and the next pulse waits for the coil."""
    factor, _, start, *_ = mod.PFC[name]
    net = (f"V1 v 0 {start + 2}\nV2 m 0 {{}}\nV3 c 0 4\nC1 s 0 1n\nB1 0 s I=V(g)>3?100u:-40u*tanh(V(s)*100)\nB2 cs 0 V=V(s)\nB3 z 0 V=V(g)>3?0:(V(s)>20m?4:0)\n"
           f"X1 n c m cs z 0 g v {name}\nR1 n 0 1k\nC2 g 0 100p\n.tran 0 600u 0 50n")
    for volts in (0.5, 1):
        found = run(net.format(volts), name)
        late = found["v(s)"].t > 250e-6
        peak = factor * 1.5 * volts + 0.025                # it goes on rising for 250 ns
        assert found["v(s)"].y[late].max() == pytest.approx(peak, rel=0.1)
        rate, _ = pulses(found["v(g)"], 3, 250e-6, 600e-6)
        assert 1 / rate == pytest.approx(peak * 1e-9 * (1 / 100e-6 + 1 / 40e-6), rel=0.15)


def loaded(name, source, nodes, load, end="20m"):
    return run(f"{source}\nX1 {nodes} {name}\n{load}\n.tran 0 {end} 0 50u", name)


@table("POINT")
def test_module_with_three_pins(name):
    volts, amps, low, high, good = mod.POINT[name]
    for supply in (low, high):
        found = loaded(name, f"V1 i 0 {supply}", "i 0 o", f"R1 o 0 {volts / amps}")
        assert last(found["v(o)"]) == pytest.approx(volts, rel=0.015)
        assert volts * amps / (-last(found["i(v1)"]) * supply) == pytest.approx(good, abs=0.03)
    short = loaded(name, f"V1 i 0 {low}", "i 0 o", "R1 o 0 1m")
    assert last(short["v(o)"]) / 1e-3 == pytest.approx(1.5 * amps, rel=0.05)


@table("ISO")
def test_insulated_module(name):
    volts, supply, amps, good, _, low, high = mod.ISO[name]
    for given in ((low, high) if low else (supply,)):
        found = loaded(name, f"V1 i 0 {given}\nV2 m 0 100\nB1 q 0 V=V(o,m)", "i 0 o m", f"R1 o m {volts / amps}")
        assert last(found["v(q)"]) == pytest.approx(volts, rel=0.03)
        assert volts * amps / (-last(found["i(v1)"]) * given) == pytest.approx(good, abs=0.06)
    free = loaded(name, f"V1 i 0 {supply}", "i 0 o 0", "R1 o 0 1G")
    assert last(free["v(o)"]) == pytest.approx(volts * (1 if low else 1.1), rel=0.02)


@table("DUAL")
def test_module_with_two_outputs(name):
    volts, supply, amps = mod.DUAL[name]
    found = loaded(name, f"V1 i 0 {supply}", "i 0 p 0 n", f"R1 p 0 {volts / amps}\nR2 n 0 {volts / amps}")
    assert [last(found["v(p)"]), last(found["v(n)"])] == pytest.approx([volts, -volts], rel=0.03)


@table("MAINS")
def test_module_for_the_mains(name):
    volts, amps, good = mod.MAINS[name]
    for effective in (85, 230):
        found = loaded(name, f"V1 l 0 SIN(0 {effective * 2**0.5} 50)", "l 0 o m", f"R1 o m {volts / amps}\nR2 m 0 1Meg\nB1 q 0 V=V(o,m)\nB2 p 0 V=-V(l)*I(V1)", "100m")
        assert mean(found["v(q)"], 60e-3) == pytest.approx(volts, rel=0.03)
        assert volts * amps / mean(found["v(p)"], 60e-3) == pytest.approx(good, abs=0.07)


def test_modules_with_values_of_your_own():
    found = run(
        "V1 i 0 24\nX1 i 0 o 0 DCDCMODULE Vo=12 Vi=24 Io=0.5\nR1 o 0 24\nV2 l 0 SIN(0 325 50)\nX2 l 0 p 0 MAINSMODULE Vo=24 Io=2\nR2 p 0 12\n.tran 0 60m 0 50u", "DCDCMODULE", "MAINSMODULE")
    assert last(found["v(o)"]) == pytest.approx(12, rel=0.02) and last(found["v(p)"]) == pytest.approx(24, rel=0.02)


@table("IGBTS")
def test_igbt_module(name):
    _, _, _, amps = mod.IGBTS[name]
    found = run(f"V1 a 0 15\nV2 b m 15\nI1 0 x {amps}\nI2 0 p {amps}\nV3 g m 0\nX1 p2 x 0 g m2 a e {name}\nRm m m2 1G\nRm2 m 0 1G\nR1 e 0 1G\nR2 p2 0 1G\nR3 p 0 1\n.tran 1u 100u", name)
    assert 1.3 < last(found["v(x)"]) < 2.8
    found = run(f"V2 b x 15\nV1 p 0 300\nI1 x 0 {amps}\nX1 p x 0 b x 0 0 {name}\n.tran 1u 100u", name)
    assert 1.3 < 300 - last(found["v(x)"]) < 2.8


@table("IPM")
def test_power_module_for_motors(logic_sim, name):
    """Phase 1 to P, phase 2 to N, phase 3 open, with a load between them."""
    _, _, _, amps, inverts = mod.IPM[name]
    on, off = (0, 5) if inverts else (5, 0)
    found = run(f"V1 v 0 15\nV2 p 0 300\nVa a 0 PULSE({off} {on} 5u 10n 10n 1 2)\nVz z 0 {off}\nX1 a z z z a z v 0 p b1 s1 b2 s2 b3 s3 0 {name}\n"
                + "\n".join(f"C{k} b{k} s{k} 1u IC=14\nRs{k} s{k} 0 10k" for k in (1, 2, 3)) + f"\nR1 s1 s2 {300 / amps * 4}\n.tran 0 15u 0 20n", name)
    assert last(found["v(s1)"]) > 296 and last(found["v(s2)"]) < 4
    assert at(found["v(s1)"], 4e-6) < 5


@table("IPM")
def test_power_modules_do_not_stop(logic_sim, name):
    """With a limit of 1 nA for the currents, ngspice gave up in some of these."""
    _, _, _, amps, inverts = mod.IPM[name]
    on, off = (0, 5) if inverts else (5, 0)
    for volts, start in ((300, 5.05), (300, 5.3), (300, 5.37), (310, 5.3), (310, 5.45), (320, 5.1), (320, 5.45), (330, 5)):
        found = run(f"V1 v 0 15\nV2 p 0 {volts}\nVa a 0 PULSE({off} {on} {start}u 10n 10n 1 2)\nVz z 0 {off}\nX1 a z z z a z v 0 p b1 s1 b2 s2 b3 s3 0 {name}\n"
                    + "\n".join(f"C{k} b{k} s{k} 1u IC=14\nRs{k} s{k} 0 10k" for k in (1, 2, 3)) + f"\nR1 s1 s2 {300 / amps * 4}\n.tran 0 15u 0 20n", name)
        assert last(found["v(s1)"]) > volts - 4


def test_bridges():
    for name in mod.BRIDGES3:
        found = run(f"V1 a 0 SIN(0 325 50)\nV2 b 0 SIN(0 325 50 0 0 -120)\nV3 c 0 SIN(0 325 50 0 0 120)\nX1 a b c p n {name}\nR1 p n 100\nB1 q 0 V=V(p,n)\n.tran 0 40m 0 50u", name)
        assert mean(found["v(q)"], 20e-3) == pytest.approx(325 * 3**0.5 * 3 / np.pi - 1.8, rel=0.01)
    for name, (_, amps) in mod.BRIDGES.items():
        found = run(f"I1 0 a {amps}\nX1 a 0 p 0 {name}\nR1 p 0 1m\n.tran 1u", name)
        assert last(found["v(a)"]) == pytest.approx(1, abs=0.15)


@table("SHUNTS")
def test_shunt_reference(name):
    volts, low, _, _, high = mod.SHUNTS[name]
    for amps in (low, high):
        assert last(run(f"I1 0 k {amps}\nX1 0 k {name}\n.tran 1u 1m", name)["v(k)"]) == pytest.approx(volts, rel=0.005)


@table("SERIES")
def test_series_reference(name):
    volts, most, drop, quiet, _, amps = mod.SERIES[name]
    for supply, current in ((volts + drop, amps / 2), (most, 0)):
        found = run(f"V1 i 0 {supply}\nX1 i 0 o {name}\nI1 o 0 {current}\nC1 o 0 1u\n.tran 10u 10m", name)
        assert last(found["v(o)"]) == pytest.approx(volts, rel=0.004 if not current else 0.02)
    assert -last(found["i(v1)"]) == pytest.approx(quiet, rel=0.1)


@table("ADJUST")
def test_adjustable_reference(name):
    volts = mod.ADJUST[name]
    found = run(f"V1 v 0 {4 * volts}\nR1 v k 300\nR2 k r 10k\nR3 r 0 10k\nX1 k 0 r {name}\n.tran 1u 2m", name)
    assert last(found["v(k)"]) == pytest.approx(2 * volts, rel=0.015)


def test_accuracy_of_currents(logic_sim):
    """A converter for the mains needs the solver to overlook more than rounding, other circuits do not."""
    tiny = "V1 h 0 300\nR1 h d 1k\nC1 b 0 100n\nX1 d 0 e b {}\n.tran 1u\n.end"
    for name, limit in (("TNY278", "100n"), ("VIPER53", "100n"), ("NCP1200_60", "1n")):
        text = "t\n" + tiny.format(name) + "\n" + library().models_for([name])
        assert f".options abstol={limit}" in translate(text.replace("\n.end\n", "\n") + "\n.end").netlist


def test_hall_sensors(logic_sim):
    for name, slope in mod.HALL.items():
        found = run(f"V1 v 0 5\nX1 v o 0 {name} Field=20\n.tran 1u 1m", name)
        assert last(found["v(o)"]) == pytest.approx(2.5 + 0.02 * slope, rel=0.01)
    for name, (on, off) in mod.HALLSW.items():
        found = run(f"V1 v 0 5\nR1 v o 10k\nV2 b 0 PWL(0 -40 10m 40 20m -40)\nX1 v o 0 b {name}\n.tran 0 20m 0 5u", name)
        field = [at(found["v(b)"], f(found["v(o)"], 2.5)[0]) for f in (falling, lambda s, y: crossings(s, y)[crossings(s, y) > 5e-3])]
        assert field == pytest.approx([on, off], abs=0.8)


def test_measuring_transformers():
    found = run("I1 0 a SIN(0 7.07 50)\nX1 a 0 s 0 ZMCT103C\nR1 s 0 100\n.tran 0 200m 100m 50u", "ZMCT103C")
    assert np.ptp(found["v(s)"].y) / 2 == pytest.approx(0.707, rel=0.05)
    found = run("V1 v 0 SIN(0 325 50)\nR2 v a 110k\nX1 a 0 s 0 ZMPT101B\nR1 s 0 100\n.tran 0 200m 100m 50u", "ZMPT101B")
    assert np.ptp(found["v(s)"].y) / 2 == pytest.approx(0.295, rel=0.05)


def test_drivers(logic_sim):
    for name, (_, drop, _) in mod.SOURCES.items():
        found = run(f"V1 v 0 24\nV2 i 0 PULSE(0 5 1m 1u 1u 1m 3m)\nX1 i v o 0 {name}\nR1 o 0 100\n.tran 0 3m 0 2u", name)
        assert at(found["v(o)"], 0.9e-3) < 0.1 and at(found["v(o)"], 1.9e-3) == pytest.approx(24 - drop, abs=0.4)
    for name, drive in (("TBD62003A", 3), ("TBD62083A", 3), ("ULN2804A", 10), ("ULN2802A", 15), ("ULN2805A", 5)):
        for volts, low in ((drive, True), (0, False)):
            found = run(f"V1 v 0 24\nV2 i 0 {volts}\nX1 i o v 0 {name}\nR1 v o 120\n.tran 1u 10u", name)
            assert (last(found["v(o)"]) < 1.3) == low and (low or last(found["v(o)"]) > 23.9)
    found = run("V1 v 0 24\nI1 0 i 1m\nX1 i o v 0 ULN2801A\nR1 v o 120\n.tran 1u 10u", "ULN2801A")
    assert last(found["v(o)"]) < 1.3


@pytest.mark.parametrize("name", mod.WHOLE)
def test_whole_driver_chip(logic_sim, name):
    """Each input switches its own output, and no other."""
    many, source = mod.WHOLE[name], name in mod.SOURCES
    supply, drive = (8, 3) if name == "ULN2003LV" else (24, {"ULN2802A": 15, "ULN2002A": 15, "ULN2804A": 10, "ULN2004A": 10}.get(name, 5))
    ends = range(1, many + 1)
    for on in (ends[:0], ends[::2], ends[-1:]):
        inputs = "\n".join(f"V{k} x{k} 0 {drive * (k in on)}\nR{k} x{k} i{k} {'2.7k' if name == 'ULN2801A' else 1}" for k in ends)
        loads = "\n".join(f"Rl{k} o{k} {0 if source else 'v'} {supply}0" for k in ends)
        nodes = " ".join([*(f"i{k}" for k in ends), *(f"o{k}" for k in ends), "v 0"])
        found = run(f"Vs v 0 {supply}\n{inputs}\n{loads}\nX1 {nodes} {name}_{many}CH\n.tran 1u 10u", f"{name}_{many}CH")
        high = [last(found[f"v(o{k})"]) > supply / 2 for k in ends]
        assert high == [(k in on) == source for k in ends]
        assert all(last(found[f"v(o{k})"]) < 1.2 for k in on) or source


def test_list_offers_only_matching_pins():
    """A whole driver can become another one with 8 outputs, but not a single driver or an encoder."""
    parts = library().parts
    offered = {p.id for p in library().alternatives(parts["ULN2803A_8CH"])}
    assert offered == {f"{n}_8CH" for n in ("ULN2801A", "ULN2802A", "ULN2803A", "ULN2804A", "ULN2805A", "TBD62083A")}
    single = {p.id for p in library().alternatives(parts["ULN2803A"])}
    assert {"ULN2003A", "ULN2802A", "ULN2805A", "TBD62083A"} < single and not single & offered
    assert [p.id for p in library().alternatives(parts["ENCODER"])] == ["ENCODER"]


def test_everyday_parts():
    found = run("V1 v 0 5\nR1 v a 10k\nR2 v b 10k\nX1 a b 0 ENCODER Speed=100\n.tran 0 40m 0 20u", "ENCODER")
    first, second = falling(found["v(a)"], 2.5), falling(found["v(b)"], 2.5)
    assert np.diff(first).mean() == pytest.approx(10e-3, rel=0.02)
    assert (second[0] - first[0]) % 10e-3 == pytest.approx(2.5e-3, rel=0.1) or (second[0] - first[0]) % 10e-3 == pytest.approx(7.5e-3, rel=0.1)
    pins = " ".join(f"a{k}" for k in range(4)) + " 0 0 0 0"
    found = run(f"V1 a0 0 1\nV2 a1 0 1\nV3 a2 0 1\nV4 a3 0 1\nX1 {pins} RN4 R=2k\nV5 c 0 1\nX2 c 0 0 0 0 0 0 0 0 RN8 R=8k\n.tran 1u", "RN4", "RN8")
    assert -last(found["i(v3)"]) == pytest.approx(0.5e-3) and -last(found["i(v5)"]) == pytest.approx(1e-3)
    for degrees, volts in ((25, 5), (79, 5), (90, 0)):
        found = run(f"V1 a 0 5\nX1 a b THERMOSTAT\nR1 b 0 1k\n.temp {degrees}\n.tran 1u", "THERMOSTAT")
        assert last(found["v(b)"]) == pytest.approx(volts, abs=0.01)
