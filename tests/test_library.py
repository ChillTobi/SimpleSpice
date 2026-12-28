"""The parts of the library behave as their datasheets say (typical values)."""

import numpy as np
import pytest

from simplespice.library import library, symbols
from simplespice.simulate import simulate

WANTED = """BC546 BC547 BC548 BC846 BC847 BC848 BC556 BC557 BC558 BC856 BC857 BC858 BSS138 BSS84
1N4148 1N4001 1N4007 2N7000 2N7002 1N5819 1N5822 SB360 LM358 LM339 TL074 LM317""".split()


def run(circuit: str, *models: str) -> dict:
    result = simulate(f"test\n{circuit}\n{library().models_for(models)}\n.end")
    return {s.name.lower(): s for s in result.signals}


def last(signals: dict, name: str) -> float:
    return float(signals[name].y[-1])


def test_wanted_parts_are_there():
    assert not [name for name in WANTED if name not in library().parts]
    assert any(name.startswith("LM2596") for name in library().parts)
    symbol = {name: library().parts[name].symbol for name in WANTED}
    assert symbol["BC546"] == symbol["BC848"] == "npn" and symbol["BC858"] == "pnp"
    assert symbol["BSS138"] == "nmos" and symbol["BSS84"] == "pmos"


@pytest.mark.parametrize("part", library().parts.values(), ids=lambda p: p.id)
def test_every_part_has_symbol_and_model(part):
    symbol = symbols().get(part.symbol)
    assert symbol is not None and symbol.pins
    if part.category in ("Diodes", "Transistors", "Parts"):
        assert part.value.lower() in library().models


@pytest.mark.parametrize("name, sign", [
    *((n, 1) for n in WANTED[:6]), *((n, -1) for n in WANTED[6:12])])
def test_bipolar_transistors(logic_sim, name, sign):
    s = run(f"Ib 0 b {sign * 6.9e-6}\nVc c 0 {sign * 5}\nQ1 c b 0 {name}\n.tran 1u", name)
    assert 200 < sign * -last(s, "i(vc)") / 6.9e-6 < 450       # gain group B
    assert 0.58 < sign * last(s, "v(b)") < 0.70


@pytest.mark.parametrize("name, vgs, vds, amps", [
    ("BSS138", 4.5, 0.2, 0.2), ("2N7002", 10, 0.2, 0.15), ("BSS84", -5, -0.1, -0.09)])
def test_mosfets(logic_sim, name, vgs, vds, amps):
    s = run(f"Vg g 0 {vgs}\nVd d 0 {vds}\nM1 d g 0 0 {name}\n.tran 1u", name)
    assert -last(s, "i(vd)") == pytest.approx(amps, rel=0.35)
    s = run(f"Vg g 0 0\nVd d 0 {vds * 50}\nM1 d g 0 0 {name}\n.tran 1u", name)
    assert abs(last(s, "i(vd)")) < 1e-6


@pytest.mark.parametrize("name, amps, volts", [
    ("1N4148", 10e-3, 0.72), ("1N4007", 1, 0.93), ("1N5819", 1, 0.45), ("1N5822", 3, 0.475),
    ("SB360", 3, 0.62)])
def test_diodes(logic_sim, name, amps, volts):
    s = run(f"I1 0 a {amps}\nD1 a 0 {name}\n.tran 1u", name)
    assert last(s, "v(a)") == pytest.approx(volts, abs=0.04)


@pytest.mark.parametrize("name, supply, slew", [("LM358", 5, 0.3e6), ("TL074", 15, 20e6)])
def test_operational_amplifiers(logic_sim, name, supply, slew):
    time = 4 / slew
    s = run(f"Vp p 0 {supply}\nVn n 0 {-supply}\nVin in 0 PULSE(-1 1 {time} 1n 1n 1 2)\n"
            f"X1 in out p n out {name}\nR1 out 0 10k\n.tran {4 * time}", name)
    t, y = s["v(out)"].t, s["v(out)"].y
    assert y[-1] == pytest.approx(1, abs=0.02)
    rise = t[np.argmax(y > 0.5)] - t[np.argmax(y > -0.5)]
    assert 1 / rise == pytest.approx(slew, rel=0.35)


def test_comparator_needs_a_pull_up(logic_sim):
    s = run("Vp p 0 5\nVin in 0 PULSE(0 5 10u 10n 10n 1 2)\nVr r 0 2.5\nX1 in r p 0 out LM339\n"
            "R1 p out 5k\n.tran 30u", "LM339")
    assert s["v(out)"].y[0] < 0.4 and last(s, "v(out)") > 4.9


def test_lm317(logic_sim):
    s = run("Vin in 0 12\nX1 in adj out LM317\nR1 out adj 240\nR2 adj 0 720\nR3 out 0 10\n"
            "C1 out 0 1u\n.tran 1m", "LM317")
    assert last(s, "v(out)") == pytest.approx(5.03, abs=0.08)


def test_lm2596(logic_sim):
    s = run("Vin in 0 12\nX1 in sw 0 out 0 LM2596_5V\nD1 0 sw 1N5822\nL1 sw out 33u\n"
            "C1 out e 220u\nR1 e 0 60m\nR2 out 0 2.5\n.tran 0 1.5m 0 1u", "LM2596_5V", "1N5822")
    out, diode = s["v(out)"], s["i(d1)"]
    late = out.t > 1.2e-3
    mean = np.trapezoid(out.y[late], out.t[late]) / (out.t[late][-1] - out.t[late][0])
    assert mean == pytest.approx(5, abs=0.1)
    assert out.y.max() < 5.5 and diode.y.min() > -5


@pytest.mark.parametrize("name, volts, amps, largest", [
    ("1N4733A", 5.1, 49e-3, 7), ("1N4742A", 12, 21e-3, 9), ("BZX84C5V1", 5.1, 5e-3, 60),
    ("BZX84C12", 12, 5e-3, 25)])
def test_zener_diodes(logic_sim, name, volts, amps, largest):
    s = run(f"I1 0 k PWL(0 {amps * 0.95} 10u {amps * 1.05})\nD1 0 k {name}\nI2 0 a 10m\n"
            f"D2 a 0 {name}\n.tran 1u 10u", name)
    v = s["v(k)"].y
    assert (v[0] + v[-1]) / 2 == pytest.approx(volts, rel=0.01)
    assert 0.3 * largest < (v[-1] - v[0]) / (0.1 * amps) <= largest
    assert 0.6 < last(s, "v(a)") < 0.9


def test_zener_with_a_chosen_voltage(logic_sim):
    s = run("I1 0 k 5m\nX1 0 k ZENER Vz=8.7\n.tran 1u", "ZENER")
    assert last(s, "v(k)") == pytest.approx(8.7, abs=0.02)


@pytest.mark.parametrize("volts", [5, 6, 8, 9, 10, 12, 15, 18, 24])
def test_fixed_regulators(logic_sim, volts):
    name = f"LM78{volts:02d}"
    s = run(f"V1 in 0 {volts + 5}\nX1 in 0 out {name}\nC1 out 0 100n\nI1 out 0 1\n"
            f"V2 low 0 {volts + 1}\nX2 low 0 drop {name}\nC2 drop 0 100n\nI2 drop 0 1\n"
            ".tran 1m", name)
    assert last(s, "v(out)") == pytest.approx(volts, rel=0.005)
    assert volts + 1 - last(s, "v(drop)") == pytest.approx(2, abs=0.1)


def test_ne555_oscillator(logic_sim):
    s = run("V1 vcc 0 9\nX1 0 c out vcc cv c dis vcc NE555\nR1 vcc dis 10k\nR2 dis c 1Meg\n"
            "C1 c 0 1u\nR3 out 0 1k\n.tran 6", "NE555")
    t, y = s["v(out)"].t, s["v(out)"].y
    edges = t[1:][(y[:-1] < 4) & (y[1:] >= 4)][1:]
    assert np.diff(edges) == pytest.approx(0.693 * 2.01, rel=0.02)
    c = s["v(c)"].y[t > edges[0]]
    assert c.min() == pytest.approx(3, abs=0.02) and c.max() == pytest.approx(6, abs=0.02)


def test_ne555_one_shot(logic_sim):
    s = run("V1 vcc 0 5\nV2 tr 0 PULSE(5 0 1m 100n 100n 10u 1)\nX1 0 tr out vcc cv c c vcc NE555\n"
            "R1 vcc c 91k\nC1 c 0 100n\n.tran 15m", "NE555")
    t, y = s["v(out)"].t, s["v(out)"].y
    high = t[y > 2.5]
    assert high[0] == pytest.approx(1e-3, abs=2e-6)
    assert high[-1] - high[0] == pytest.approx(1.0986 * 9.1e-3, rel=0.01)
    assert not any(k.startswith("x1.s ") for k in s)


@pytest.mark.parametrize("duty", [0, 0.1, 0.5, 0.93, 1])
def test_pwm_source(logic_sim, duty):
    s = run(f"V1 d 0 {duty}\nX1 p 0 d PWM F=20k Vhigh=12 Vlow=-2\nR1 p 0 1k\n.tran 500u", "PWM")
    t, y = s["v(p)"].t, s["v(p)"].y
    mean = np.trapezoid(y, t) / t[-1] if hasattr(np, "trapezoid") else np.trapz(y, t) / t[-1]
    assert (mean + 2) / 14 == pytest.approx(duty, abs=0.002)
    if 0 < duty < 1:
        assert np.count_nonzero((y[:-1] < 5) & (y[1:] >= 5)) in (9, 10)
        assert (y.min(), y.max()) == pytest.approx((-2, 12), abs=0.01)


def test_pwm_source_that_floats_with_an_open_input(logic_sim):
    s = run("V1 n 0 100\nX1 p n d PWM Duty=0.25\nR1 p n 1k\n.tran 1m", "PWM")
    y = s["v(p)"].y
    assert (y.min(), y.max()) == pytest.approx((100, 105), abs=0.01)


@pytest.mark.parametrize("position", [0, 0.25, 1])
def test_potentiometer(logic_sim, position):
    s = run(f"V1 a 0 10\nV2 s 0 {position}\nX1 a 0 w s POT R=5k\nX2 b 0 b2 s2 POT Pos=0.3\n"
            "V3 b 0 1\n.tran 1u", "POT")
    assert last(s, "v(w)") == pytest.approx(10 * position, abs=0.01)
    assert last(s, "i(v1)") == pytest.approx(-2e-3, rel=0.01)
    assert last(s, "v(b2)") == pytest.approx(0.3, abs=0.001)
