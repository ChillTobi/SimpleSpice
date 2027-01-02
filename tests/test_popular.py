# ruff: noqa: E501 - netlists are easier to read in long lines
"""The parts of popular.lib do what their descriptions say."""

import re
import subprocess
import sys
from pathlib import Path

import numpy as np
import pytest
from test_chips import at, crossings
from test_devices import falling, last
from test_library import run

from simplespice.library import library
from simplespice.simulate import simulate

ROOT = Path(__file__).parents[1]
sys.path.insert(0, str(ROOT / "tools"))
import make_popular as pop  # noqa: E402

TEXT = pop.LIB.read_text(encoding="utf-8")
NAMES = {n for n in re.findall(r"^\.subckt (\S+)", TEXT, re.M) if not n.startswith("SSP_")}
REGULATORS = list(pop.regulators())



def mean(signal, start, end):
    t = np.linspace(start, end, 4001)
    return float(np.mean(np.interp(t, signal.t, signal.y)))


def table(name):
    data = getattr(pop, name)
    return pytest.mark.parametrize("name", list(data))


def test_file_is_up_to_date():
    subprocess.run([sys.executable, str(ROOT / "tools/make_popular.py")], check=True)
    assert pop.LIB.read_text(encoding="utf-8") == TEXT


def test_catalogue():
    parts = library().parts
    missing = [n for n in NAMES | set(pop.BIPOLARS) if n not in parts]
    assert not missing
    assert len(NAMES) + len(pop.BIPOLARS) == 780


@pytest.mark.parametrize("start", range(0, len(REGULATORS), 20))
def test_regulators(start):
    """Twenty in one circuit: the voltage at a tenth of the current, and at all of it with the smallest input."""
    some = REGULATORS[start:start + 20]
    lines = []
    for k, (name, volts, _, amps, drop, *_) in enumerate(some):
        lines += [f"Va{k} a{k} 0 {volts + drop + 1}", f"Xa{k} a{k} 0 b{k} {name}", f"Ia{k} b{k} 0 {amps / 10}",
                  f"Vc{k} c{k} 0 {volts + drop}", f"Xc{k} c{k} 0 d{k} {name}", f"Ic{k} d{k} 0 {amps}"]
    found = run("\n".join(lines) + "\n.tran 1u 20u", *(p[0] for p in some))
    for k, (name, volts, *_) in enumerate(some):
        assert last(found[f"v(b{k})"]) == pytest.approx(volts, rel=.01), name
        assert last(found[f"v(d{k})"]) == pytest.approx(volts, rel=.06), name


@table("OPAMPS")
def test_opamps(name):
    """The gain with feedback, the supply current and the bandwidth."""
    mhz, _, _, ma, low, high, top, bottom, _, _, _ = pop.OPAMPS[name]
    supply = min(high, 10 if low < 10 else low + 2)
    found = run(f"V1 v 0 {supply}\nV2 i 0 DC {supply / 2} AC 1\nX1 i o v 0 o {name}\nR1 o m 1Meg\nVm m 0 {supply / 2}\n"
                f".ac dec 20 {mhz * 1e3} {mhz * 1e8}", name)
    size = np.abs(found["v(o)"].y)
    corner = float(np.interp(-.7071, -size, np.abs(found["v(o)"].t)))
    assert mhz * .6e6 < corner < mhz * 2.5e6
    found = run(f"V1 v 0 {supply}\nV2 i 0 {supply / 2}\nX1 i o v 0 o {name}\n.tran 1u 20u", name)
    assert last(found["v(o)"]) == pytest.approx(supply / 2, abs=.01 + supply / 10 ** (pop.OPAMPS[name][9] / 20))
    assert -last(found["i(v1)"]) * 1e3 == pytest.approx(ma, rel=.2, abs=.002)


@pytest.mark.parametrize("name", [*pop.OPEN, *pop.PUSH])
def test_comparators(name):
    low, high = (pop.OPEN.get(name) or pop.PUSH[name])[-2:]
    supply = min(high, max(low * 1.2, 5))
    found = run(f"V1 v 0 {supply}\nV2 i 0 PULSE({supply / 2 - .1} {supply / 2 + .1} 1m 1u 1u 1m 2m)\nVr r 0 {supply / 2}\nX1 i r v 0 o {name}\nR1 v o 10k\n.tran 1u 3m", name)
    assert at(found["v(o)"], .9e-3) < .5 and at(found["v(o)"], 1.9e-3) > supply - .5
    assert at(found["v(o)"], 2.9e-3) < .5


@table("INAMPS")
def test_instrumentation_amplifiers(name):
    kilo = pop.INAMPS[name][0]
    resistor = "" if name == "INA131" else f"Rg g1 g2 {kilo * 1e3 / 9}\n"
    found = run(f"V1 v 0 12\nV2 n 0 -12\nVa a 0 1.01\nVb b 0 1\n{resistor}X1 a b g1 g2 v n o 0 {name}\n.tran 1u 20u", name)
    assert last(found["v(o)"]) == pytest.approx(1 if name == "INA131" else .1, rel=.02)


@table("DIFFAMPS")
def test_difference_amplifiers(name):
    first, second, *_ = pop.DIFFAMPS[name]
    found = run(f"V1 v 0 7\nV2 n 0 -7\nVa a 0 1.3\nVb b 0 1\nVr r 0 1\nX1 a b v n o r o {name}\n.tran 1u 20u", name)
    assert last(found["v(o)"]) == pytest.approx(1 + .3 * second / first, rel=.01)


@table("MULTIPLIERS")
def test_multipliers(name):
    supply = "V1 v 0 15\nV2 n 0 -15\n"
    found = run(f"{supply}Va a 0 5\nVb b 0 -4\nX1 a 0 b 0 o 0 o v n {name}\n.tran 1u 20u", name)
    assert last(found["v(o)"]) == pytest.approx(-2, abs=.01)
    # the quotient: X times OUT is ten times Z
    found = run(f"{supply}Va a 0 5\nVb b 0 2\nX1 a 0 0 o b 0 o v n {name}\n.tran 1u 100u", name)
    assert last(found["v(o)"]) == pytest.approx(-4, abs=.02)


@table("OPTOS")
def test_optocouplers(name):
    share, ma = pop.OPTOS[name]
    found = run(f"V1 v 0 5\nI1 0 a {ma}m\nX1 a 0 v e {name}\nVe e 0 0\n.tran 1u 20u", name)
    assert last(found["i(ve)"]) * 1e5 == pytest.approx(share * ma, rel=.2)


@table("FAST")
def test_fast_optocouplers(name):
    share, ma, ns, _ = pop.FAST[name]
    wanted = share * ma / 100
    time = 30 * ns
    found = run(f"V1 v 0 5\nI1 0 a PULSE(0 {ma}m {time}n 1n 1n {time}n 1)\nX1 a 0 v o b 0 {name}\nR1 v o {8 / wanted:.4g}k\n.tran {time / 200:.4g}n {3 * time}n", name)
    assert at(found["v(o)"], .9e-9 * time) > 4.9 and at(found["v(o)"], 1.9e-9 * time) < .5 and last(found["v(o)"]) > 4.5
    start = falling(found["v(o)"], 2.5)[0] - time * 1e-9
    assert ns * .3e-9 < start < ns * 3e-9


@table("LINEAR")
def test_linear_optocouplers(name):
    """An op-amp keeps the first photodiode at 1 V / 100k, so the other side shows the same volt."""
    share, ratio = pop.LINEAR[name]
    found = run(f"V1 v 0 10\nV2 i 0 PWL(0 0.2 1m 1)\nX1 i p v 0 o LM358\nR1 o a 150\nX2 a 0 v p w q {name}\nR2 p 0 50k\n"
                f"C1 o p 100p\nV3 w 0 5\nR3 q 0 50k\n.tran 1u 2m", name, "LM358")
    assert last(found["v(p)"]) == pytest.approx(1, abs=.02)
    assert last(found["v(q)"]) == pytest.approx(ratio, abs=.03)


@table("BARRIERS")
def test_light_barriers(name):
    share = pop.BARRIERS[name][0]
    found = run(f"V1 v 0 5\nI1 0 a 20m\nX1 a 0 v e x {name}\nVe e 0 0\nVx x 0 PWL(0 1 1m 1 1.01m 0 3m 0)\n.tran 10u 3m", name)
    assert at(found["i(ve)"], .9e-3) == pytest.approx(.2e-3 * share, rel=.1)
    assert last(found["i(ve)"]) < 1e-6
    found = run(f"V1 v 0 5\nI1 0 a 20m\nX1 a 0 v e x {name}\nVe e 0 0\nRx x y 1G\nRy y 0 1\n.tran 1u 20u", name)
    assert last(found["i(ve)"]) == pytest.approx(.2e-3 * share, rel=.1)


@table("PHOTO")
def test_mosfet_relays(name):
    _, amps, ohms, ma, on, off = pop.PHOTO[name]
    end = 4 * (on + off)
    found = run(f"I1 0 a PULSE(0 {1.3 * ma}m 0 1u 1u {end / 2}m 1)\nX1 a 0 d 0 {name}\nV1 v 0 5\nR1 v d {20 * ohms}\n.tran {end / 400}m {end}m", name)
    assert at(found["v(d)"], .45e-3 * end) == pytest.approx(5 / 21, rel=.1)
    assert last(found["v(d)"]) > 4.9


@table("SINKS")
def test_led_drivers(logic_sim, name):
    """Shifts in 1 0 1 0 ..., and the currents appear with LE and go with OE."""
    many, factor, amps, *_ = pop.SINKS[name]
    ohms = factor * 1250 / 10
    outputs = " ".join(f"o{k}" for k in range(many))
    loads = "\n".join(f"R{k} v o{k} 100" for k in range(many))
    found = run(f"V1 v 0 5\nV2 d 0 PULSE(5 0 1.5u 1n 1n 0.999u 2u)\nV3 c 0 PULSE(0 5 1u 1n 1n 0.5u 1u {many})\n"
                f"V4 l 0 PULSE(0 5 {many + 1}u 1n 1n 1u 1)\nV5 e 0 PWL(0 0 {many + 4}u 0 {many + 4.01}u 5)\nRx x 0 {ohms}\n"
                f"X1 d c l e x {outputs} s v 0 {name}\n{loads}\n.tran 0.1u {many + 6}u", name)
    amount = [(5 - at(found[f"v(o{k})"], (many + 3) * 1e-6)) * 10 for k in range(many)]
    # the first bit, a 1, is at the last output
    assert amount == pytest.approx([10.0 if (many - 1 - k) % 2 == 0 else 0 for k in range(many)], abs=.5)
    assert all(last(found[f"v(o{k})"]) > 4.99 for k in range(many))
    assert at(found["v(s)"], (many + 3) * 1e-6) > 4.5


@table("BRIDGES")
def test_motor_drivers(logic_sim, name):
    (high, low), amps, _, inputs, least, most = pop.BRIDGES[name]
    supply = min(most, max(least * 1.3, 9))
    load = supply / (amps / 2) - high - low
    found = run(f"V1 v 0 {supply}\nV2 a 0 PULSE(0 5 1m 1u 1u 1m 1)\nV3 b 0 PULSE(0 5 3m 1u 1u 1m 1)\nX1 v a b 0 p q {name}\nR1 p q {load}\n.tran 5u 5m", name)
    there, back = (at(found["v(p)"], t) - at(found["v(q)"], t) for t in (1.8e-3, 3.8e-3))
    assert there == pytest.approx(amps / 2 * load, rel=.05) and back == pytest.approx(-there, rel=.03)
    assert abs(at(found["v(p)"], 2.8e-3) - at(found["v(q)"], 2.8e-3)) < .1


@table("GATES")
def test_gate_drivers(name):
    *_, inverted = pop.GATES[name]
    found = run(f"V1 v 0 12\nV2 i 0 PULSE(0 5 1u 1n 1n 2u 1)\nX1 i v 0 o {name}\nC1 o 0 1n\n.tran 2n 5u", name)
    on, off = at(found["v(o)"], 2.8e-6), last(found["v(o)"])
    assert (on > 11.5 and off < .5) if not inverted else (on < .5 and off > 11.5)


@table("HALVES")
def test_half_bridge_drivers(name):
    found = run(f"V1 v 0 12\nV2 h 0 PULSE(0 5 2u 1n 1n 2u 1)\nV3 l 0 PULSE(0 5 6u 1n 1n 2u 1)\nV4 b s 11\nV5 s 0 40\n"
                f"X1 h l v 0 b ho s lo {name}\nC1 ho s 1n\nC2 lo 0 1n\n.tran 5n 10u", name)
    assert at(found["v(ho)"], 3.8e-6) > 50 and at(found["v(ho)"], 7e-6) < 40.5
    assert at(found["v(lo)"], 7.8e-6) > 11.5 and at(found["v(lo)"], 3.8e-6) < .5


@table("OPTODRIVERS")
def test_gate_optocouplers(name):
    _, _, ma, low, high, _ = pop.OPTODRIVERS[name]
    found = run(f"V1 v 0 18\nI1 0 a PULSE(0 {3 * ma}m 2u 10n 10n 3u 1)\nX1 a 0 v o 0 {name}\nC1 o 0 1n\n.tran 10n 9u", name)
    assert at(found["v(o)"], 4.5e-6) > 17 and last(found["v(o)"]) < .5


@table("UJTS")
def test_unijunction_transistors(name):
    """The classic oscillator: the capacitor charges up to the ratio and then empties."""
    ratio, _ = pop.UJTS[name]
    found = run(f"V1 v 0 12\nR1 v e 22k\nC1 e 0 100n ic=0\nR2 v p 100\nR3 q 0 47\nX1 e q p {name}\n.tran 2u 20m uic", name)
    wave = found["v(e)"]
    late = wave.y[wave.t > 5e-3]
    assert late.max() == pytest.approx(12 * ratio + .5, abs=.5) and late.min() < 2.5
    period = np.mean(np.diff(crossings(wave, 5)))
    assert period == pytest.approx(22e3 * 1e-7 * np.log(1 / (1 - ratio)), rel=.3)
    assert found["v(q)"].y.max() > 1


@table("PUTS")
def test_programmable_unijunction_transistors(name):
    found = run(f"V1 v 0 10\nR1 v a 470k\nC1 a 0 100n ic=0\nR2 v g 27k\nR3 g 0 47k\nX1 a g k {name}\nR4 k 0 22\n.tran 20u 300m uic", name)
    wave = found["v(a)"]
    late = wave.y[wave.t > .1]
    assert late.max() == pytest.approx(10 * 47 / 74 + .5, abs=.5) and late.min() < 2
    assert len(falling(wave, 4)) >= 3


def test_723():
    """Divides the reference to 5 V, and limits the current to 65 mA."""
    circuit = ("V1 v 0 12\nR1 r p 2.15k\nR2 p 0 5k\nX1 p n r c o s v v l z 0 LM723\nRs l s 10\nVz o l 0\nR3 s n 1.5k\nC1 c n 100p\nC2 s 0 1u\n"
               "R4 s 0 {load}\n.tran 1u 2m")
    circuit = circuit.replace("X1 p n r c o s v v l z 0", "X1 p n r c l s v v l z 0").replace("Vz o l 0\n", "")
    assert last(run(circuit.format(load=200), "LM723")["v(s)"]) == pytest.approx(5, abs=.06)
    low = last(run(circuit.format(load=10), "LM723")["v(s)"])
    assert low / 10 == pytest.approx(.065, abs=.012)


def test_l200():
    circuit = "V1 v 0 20\nX1 v l 0 r o L200\nRs o l 0.45\nR2 l r 2.7k\nR1 r 0 820\nC1 l 0 1u\nR3 l 0 {load}\n.tran 1u 3m"
    assert last(run(circuit.format(load=50), "L200")["v(l)"]) == pytest.approx(2.77 * (1 + 2700 / 820), rel=.01)
    assert last(run(circuit.format(load=3), "L200")["v(l)"]) / 3 == pytest.approx(1, rel=.06)


def test_servo(logic_sim):
    for width, angle in ((1, 45), (2.5, 180)):
        found = run(f"V1 v 0 5\nV2 s 0 PULSE(0 5 1m 1u 1u {width}m 20m)\nX1 v 0 s p SERVO\n.tran 50u 400m", "SERVO")
        assert last(found["v(p)"]) * 100 == pytest.approx(angle, abs=2)
        assert at(found["v(p)"], 1e-3) == pytest.approx(.9, abs=.01)
    # 90 degrees with 600 degrees per second
    assert crossings(found["v(p)"], 1.35)[0] == pytest.approx(.0785, abs=.01)


def test_ultrasonic_sensor(logic_sim):
    found = run("V1 v 0 5\nV2 t 0 PULSE(0 5 100u 1u 1u 10u 20m)\nX1 v t e 0 HCSR04 Dist=100\n.tran 20u 35m", "HCSR04")
    up, down = crossings(found["v(e)"], 2.5)[:2], falling(found["v(e)"], 2.5)[:2]
    assert len(down) >= 2 and len(up) == 2
    assert found["v(e)"].y.max() == pytest.approx(5, abs=.1)
    ends = np.sort(np.concatenate([down, [t for t in up if all(abs(t - d) > 1e-5 for d in down)]]))
    assert ends[1] - ends[0] == pytest.approx(5.83e-3, rel=.02) or ends[0] - up[0] == pytest.approx(5.83e-3, rel=.02)


def test_sensor_modules():
    found = run("V1 v 0 5\nX1 v a 0 PIR_SR501 On=1m Hold=2m\nX2 v b 0 TTP223 On=2m For=1m\n.tran 10u 5m", "PIR_SR501", "TTP223")
    assert [round(at(found["v(a)"], t), 1) for t in (.5e-3, 2e-3, 4e-3)] == [0, 3.3, 0]
    assert at(found["v(b)"], 1e-3) < .1 and at(found["v(b)"], 2.5e-3) > 4.8 and last(found["v(b)"]) < .1


@table("IRRECEIVERS")
def test_infrared_receivers(logic_sim, name):
    """Blinking light pulls the output low. Steady light and another frequency do not."""
    khz = pop.IRRECEIVERS[name]
    for kilohertz, heard in ((khz, True), (khz * 1.6, False), (.001, False)):
        found = run(f"V1 v 0 5\nV2 s 0 PULSE(0 1 0 1u 1u {.5 / kilohertz}m {1 / kilohertz}m)\nV3 g 0 PULSE(0 1 0.5m 1u 1u 1m 1)\nB1 i 0 V=V(s)*V(g)\n"
                    f"X1 v o 0 i {name}\n.tran 1u 3m", name)
        assert (at(found["v(o)"], 1.4e-3) < .5) == heard
        assert at(found["v(o)"], .4e-3) > 4.5 and last(found["v(o)"]) > 4.5


def test_buzzers():
    found = run("V1 a 0 5\nX1 a 0 BUZZER\n.tran 5u 20m", "BUZZER")
    assert -mean(found["i(v1)"], 5e-3, 20e-3) == pytest.approx(.03, rel=.15)
    assert len(falling(found["i(v1)"], -.03)) == pytest.approx(46, abs=2)
    found = run("V1 a 0 DC 0 AC 1\nX1 a 0 BUZZER_PASSIVE\n.ac dec 100 200 20k", "BUZZER_PASSIVE")
    # the real part of the impedance has its peak at the tone, the coil adds only to the imaginary one
    ohms = (-1 / found["i(v1)"].y).real
    assert np.abs(found["i(v1)"].t)[np.argmax(ohms)] == pytest.approx(2400, rel=.02)
    assert ohms.max() == pytest.approx(32, rel=.05)


def test_joystick_and_keypads():
    found = run("V1 v 0 5\nX1 v 0 x y s JOYSTICK X=0.2 Y=0.9 Press=1\nR1 v s 10k\n.tran 1u 20u", "JOYSTICK")
    assert [last(found[f"v({n})"]) for n in "xys"] == pytest.approx([1, 4.5, 0], abs=.02)
    for columns in (4, 3):
        rows, cols = "r1 r2 r3 r4", " ".join(f"c{k}" for k in range(1, columns + 1))
        pulls = "\n".join(f"Rc{k} v c{k} 10k" for k in range(1, columns + 1))
        for key in (0, 1, columns + 2, 4 * columns):
            found = run(f"V1 v 0 5\n{pulls}\n" + "\n".join(f"Rr{k} r{k} 0 1" for k in range(1, 5)) + f"\nX1 {rows} {cols} KEYPAD4X{columns} Key={key}\n.tran 1u 20u", f"KEYPAD4X{columns}")
            low = [k for k in range(1, columns + 1) if last(found[f"v(c{k})"]) < 1]
            assert low == ([(key - 1) % columns + 1] if key else [])


def test_displays():
    """Only the LED between the driven pins is lit."""
    pins = " ".join([*(f"r{k}" for k in range(1, 9)), *(f"c{k}" for k in range(1, 9))])
    others = "\n".join(f"Ro{k} r{k} 0 10k\nRk{k} c{k} v 10k" for k in range(1, 9) if k != 3)
    found = run(f"V1 v 0 5\nR1 v r3 300\nX1 {pins} LEDMATRIX8X8\nVc c3 0 0\n{others}\n.tran 1u 20u", "LEDMATRIX8X8")
    assert last(found["i(vc)"]) == pytest.approx(.0102, rel=.1)
    for digits in (2, 4):
        commons = [f"c{d}" for d in range(1, digits + 1)]
        for kind in ("CC", "CA"):
            name = f"SEG7X{digits}_{kind}"
            sign = 1 if kind == "CC" else -1
            idle = "\n".join(f"Ri{c} {c} v {1000}" for c in commons[1:])
            found = run(f"V1 v 0 {5 * sign}\nR1 v a 300\nX1 a b c d e f g h {' '.join(commons)} {name}\nVm {commons[0]} 0 0\n{idle}\n.tran 1u 20u", name)
            assert abs(last(found["i(vm)"])) == pytest.approx(.0102, rel=.1)
    found = run("V1 v 0 5\n" + "\n".join(f"R{k} v a{k} 300" for k in range(1, 11)) + f"\nX1 {' '.join(f'a{k}' for k in range(1, 11))} {'0 ' * 10} BARGRAPH10\n.tran 1u 20u", "BARGRAPH10")
    assert -last(found["i(v1)"]) == pytest.approx(.102, rel=.1)


STATES = ["BD", "D", "AD", "A", "AC", "C", "BC", "B"]


@pytest.mark.parametrize("half, backwards", [(1, 0), (1, 1), (0, 0), (0, 1)])
def test_l297_steps(logic_sim, half, backwards):
    found = run(f"V1 v 0 5\nV2 k 0 PULSE(0 5 100u 1u 1u 50u 100u)\nV3 r 0 PWL(0 0 20u 0 21u 5)\nVd d 0 {0 if backwards else 5}\nVh h 0 {5 * half}\n"
                "X1 k d h r v v 0 0 v a b c d1 i1 i2 o v 0 L297\nR1 v o 10k\n.tran 1u 1m", "L297")
    step = (1 if half else 2) * (-1 if backwards else 1)
    for k in range(8):
        time = (80 + 100 * k) * 1e-6
        on = "".join(p for p, n in zip("ABCD", ("a", "b", "c", "d1"), strict=True) if at(found[f"v({n})"], time) > 2.5)
        state = (k * step) % 8
        assert on == STATES[state]
        assert (at(found["v(o)"], time) > 2.5) == (state == 0)
        assert (at(found["v(i1)"], time) > 2.5) == ("A" in on or "B" in on)


def test_l297_limits_the_current(logic_sim):
    """With a coil and a sense resistor the current stays near VREF over the resistor."""
    found = run("V1 v 0 5\nV3 r 0 PWL(0 0 20u 0 21u 5)\nVr ref 0 0.5\nX1 0 v v r v ref s 0 v a b c d i1 i2 o v 0 L297\n"
                "S1 x s b 0 SW\nVm m 0 24\nL1 m x 10m\nRl m0 x 1Meg\nD1 x m DD\nRs s 0 0.5\nR1 v o 10k\n.model DD D(Is=1e-9 Rs=0.05 Cjo=100p)\nCs x 0 100p\n.model SW SW(Vt=2.5 Vh=0.1 Ron=0.2 Roff=1Meg)\n.tran 1u 3m", "L297")
    wave = found["i(l1)"]
    late = wave.y[wave.t > 1.5e-3]
    assert late.max() == pytest.approx(1, abs=.06) and late.min() > .8


def test_mc33035(logic_sim):
    """Six steps in both directions, the speed, the brake, the limit of the current and a wrong sensor."""
    steps = [(1, 0, 1), (1, 0, 0), (1, 1, 0), (0, 1, 0), (0, 1, 1), (0, 0, 1)]
    circuit = ("V1 v 0 12\nVa a 0 {a}\nVb b 0 {b}\nVc c 0 {c}\nVf f 0 {f}\nVe e 0 {speed}\nVk k 0 {brake}\nVi i 0 {sense}\n"
               "X1 a b c f n k e i at bt ct ab bb cb flt v 0 MC33035\nR1 v at 4.7k\nR2 v bt 4.7k\nR3 v ct 4.7k\nR4 v flt 4.7k\n.tran 0.2u 200u")

    def outputs(hall, f=5, speed=4.5, brake=0, sense=0):
        a, b, c = (5 * h for h in hall)
        found = run(circuit.format(a=a, b=b, c=c, f=f, speed=speed, brake=brake, sense=sense), "MC33035")
        upper = [k for k in "abc" if mean(found[f"v({k}t)"], 80e-6, 200e-6) < 2]
        lower = {k: mean(found[f"v({k}b)"], 80e-6, 200e-6) / 10.5 for k in "abc"}
        return upper, lower, last(found["v(flt)"]) > 6

    pairs = []
    for hall in steps:
        for f in (5, 0):
            upper, lower, fine = outputs(hall, f)
            on = [k for k in "abc" if lower[k] > .8]
            assert len(upper) == len(on) == 1 and upper != on and fine
            pairs.append((upper[0], on[0]))
    assert len(set(pairs[::2])) == 6
    assert all(ahead == back[::-1] for ahead, back in zip(pairs[::2], pairs[1::2], strict=True))
    assert max(outputs(steps[0], speed=2.8)[1].values()) == pytest.approx(.47, abs=.07)
    upper, lower, _ = outputs(steps[0], brake=5)
    assert not upper and min(lower.values()) > .9
    assert outputs((1, 1, 1))[0] == [] and not outputs((1, 1, 1))[2]
    assert max(outputs(steps[0], sense=.15)[1].values()) < .2


def test_and_or_invert(logic_sim):
    for bits in range(32):
        a, b, c, d, off = ((bits >> k) & 1 for k in range(5))
        sources = "\n".join(f"V{k} {k} 0 {5 * v}" for k, v in zip("abcdi", (a, b, c, d, off), strict=True))
        found = run(f"{sources}\nX1 a b c d i y CD4085\n.tran 10n 2u", "CD4085")
        assert (last(found["v(y)"]) > 2.5) == (not (a and b or c and d or off))
    for high, out in (("", 1), ("a", 1), ("ab", 0), ("cd", 0), ("ef", 0), ("gh", 0), ("bcfg", 1), ("i", 0)):
        sources = "\n".join(f"V{k} {k} 0 {5 * (k in high)}" for k in "abcdefghi")
        found = run(f"{sources}\nVn n 0 5\nX1 a b c d e f g h i n y CD4086\nX2 a b c d e f g h i 0 z CD4086\n.tran 10n 2u", "CD4086")
        assert (last(found["v(y)"]) > 2.5) == out and last(found["v(z)"]) < 1


def test_long_divider(logic_sim):
    """With 5 stages instead of 24, and the real one only until its reset."""
    short = pop.divider_4521("4521", pop.CD, 3, 5).text().replace("CD4521", "SHORT")
    found = simulate("* test\nV1 i 0 PULSE(0 5 2u 10n 10n 1u 2u)\nV2 r 0 PULSE(5 0 1u 10n 10n 1 2)\nX1 i r q3 q4 q5 SHORT\n"
                     f".tran 0.1u 70u\n{short}\n.end")
    found = {s.name.lower(): s for s in found.signals}
    # the falling edges of the clock count, the first one is at 3 us
    assert [crossings(found[f"v(q{k})"], 2.5)[0] for k in (3, 4, 5)] == pytest.approx([9.4e-6, 17.4e-6, 33.4e-6], abs=.7e-6)
    pins = " ".join(f"q{k}" for k in range(18, 25))
    found = run(f"V1 i 0 PULSE(0 5 2u 10n 10n 1u 2u)\nV2 r 0 PULSE(5 0 1u 10n 10n 1 2)\nX1 i r {pins} CD4521\n.tran 0.1u 20u", "CD4521")
    assert all(last(found[f"v(q{k})"]) < .1 for k in range(18, 25))


def test_cd4047(logic_sim):
    found = run("V1 a 0 PULSE(0 5 20u 10n 10n 1 2)\nX1 a 0 o q n CD4047 R=10k C=1n\n.tran 0.1u 1m", "CD4047")
    period = np.diff(falling(found["v(o)"], 2.5))[3:]
    assert np.mean(period) == pytest.approx(22e-6, rel=.05)
    assert np.mean(np.diff(falling(found["v(q)"], 2.5))[2:]) == pytest.approx(44e-6, rel=.05)
    assert at(found["v(q)"], 500e-6) + at(found["v(n)"], 500e-6) == pytest.approx(5, abs=.5)


def test_more_hc(logic_sim):
    found = run("V1 a 0 PULSE(0 5 1u 1n 1n 1u 1)\nV2 e 0 PULSE(5 0 1.5u 1n 1n 1 2)\nX1 0 0 0 0 0 a 0 0 y w 74HC4078\nX2 a e q n 74HC75\n.tran 10n 4u", "74HC4078", "74HC75")
    assert at(found["v(y)"], .9e-6) > 4.5 and at(found["v(y)"], 1.4e-6) < .5 and at(found["v(w)"], 1.4e-6) > 4.5
    # the latch keeps the 1 that was there when EN went low
    assert at(found["v(q)"], .9e-6) < .5 and last(found["v(q)"]) > 4.5 and last(found["v(n)"]) < .5
