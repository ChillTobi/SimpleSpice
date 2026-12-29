"""The parts of the library behave as their datasheets say (typical values)."""

import numpy as np
import pytest

from simplespice.library import library, symbols
from simplespice.measure import compute, cut, find_edges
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


def test_pwm_takes_a_new_duty_cycle_at_the_start_of_a_period(logic_sim):
    """0.2 changes to 0.7 at 10 % of a period, to 0.3 at 50 %, and to 0.6 and back within one."""
    s = run("V1 d 0 PWL(0 .2 110u .2 110.1u .7 250u .7 250.1u .3 420u .3 420.1u .6 480u .6 480.1u .3)\n"
            "X1 p 0 d PWM F=10k\nR1 p 0 1k\n.tran 700u", "PWM")["v(p)"]
    up = find_edges(s.t, s.y, 2.5, True)[0]
    down = find_edges(s.t, s.y, 2.5, False)[0]
    assert up[:6] == pytest.approx(np.arange(1, 7) * 1e-4, abs=2e-7)
    assert len(down) == 7           # one pulse in every period
    assert (down - np.arange(7) * 1e-4) * 1e4 == pytest.approx(
        [.2, .2, .7, .3, .3, .3, .3], abs=2e-3)


@pytest.mark.parametrize("frequency", [100, 1e6])
def test_pwm_with_a_moving_duty_cycle(logic_sim, frequency):
    T = 1 / frequency
    s = run(f"V1 d 0 SINE(.5 .5 {frequency / 20})\nX1 p 0 d PWM F={frequency}\nR1 p 0 1k\n"
            f".tran {20 * T}", "PWM")["v(p)"]
    for n in range(20):
        t, y = cut(s.t, s.y, (n + .0005) * T, (n + .9985) * T)
        duty = compute(t, y)["mean"] / 5
        wanted = .5 + .5 * np.sin(2 * np.pi * n / 20)
        assert duty == pytest.approx(wanted, abs=.03 if frequency > 1e5 else .003)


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


def gain(signals: dict, name: str, frequency: float) -> float:
    s = signals[name]
    return 20 * np.log10(np.interp(frequency, s.t, abs(s.y)))


@pytest.mark.parametrize("name, impedance, loss", [
    ("RG58", 50, 16), ("RG174", 50, 29), ("RG316", 50, 27), ("RG213", 50, 7), ("RG59", 75, 11),
    ("RG6", 75, 6.6), ("CAT5E", 100, 21)])
def test_loss_of_cables(logic_sim, name, impedance, loss):
    """In 100 m at 100 MHz; here on 25 m. It grows with the root of the frequency, and there is
    no reflection with the right resistance at the end."""
    s = run(f"V1 s 0 0 AC 2\nR1 s a {impedance}\nX1 a 0 b 0 {name} Len=25\nR2 b 0 {impedance}\n"
            ".ac dec 100 1Meg 1G", name)
    for frequency in (1e7, 1e8, 4e8):
        assert -gain(s, "v(b)", frequency) == pytest.approx(
            loss / 4 * (frequency / 1e8) ** 0.5, rel=0.1, abs=0.1)
    assert abs(s["v(a)"].y) == pytest.approx(1, abs=1e-6)


def test_loss_of_the_insulation(logic_sim):
    s = run("V1 s 0 0 AC 2\nR1 s a 50\nX1 a 0 b 0 TLINE Len=0.5 Loss=0 TanD=0.02\nR2 b 0 50\n"
            ".ac dec 100 10Meg 5G", "TLINE")
    for frequency in (1e8, 1e9, 3e9):
        want = 8.686 * np.pi * frequency * 0.02 * 0.5 / (0.66 * 2.998e8)
        assert -gain(s, "v(b)", frequency) == pytest.approx(want, rel=0.15)


def test_quarter_wave_line(logic_sim):
    """Open at the end, it is a short circuit: 0.66 m at a velocity of 0.66 c, 75 MHz."""
    s = run("I1 0 a AC 1\nX1 a 0 b 0 TLINE Len=0.66 Loss=0\nR1 b 0 1G\n.ac lin 101 50Meg 100Meg",
            "TLINE")["v(a)"]
    assert s.t[np.argmin(abs(s.y))] == pytest.approx(75e6, rel=0.01)
    assert s.y.imag[0] < 0 < s.y.imag[-1]           # a capacitor below, an inductor above


@pytest.mark.parametrize("width, impedance", [("2.9m", 51), ("1m", 87), ("6m", 31)])
def test_impedance_of_a_microstrip(logic_sim, width, impedance):
    """FR4, 1.55 mm. At the end of a long line only its own impedance is seen."""
    s = run(f"I1 0 a AC 1\nX1 a 0 b 0 MICROSTRIP Len=10 W={width}\nR1 b 0 1Meg\n.ac lin 9 2G 3G",
            "MICROSTRIP")["v(a)"]
    assert np.mean(abs(s.y)) == pytest.approx(impedance, rel=0.02)


@pytest.mark.parametrize("line", ["X1 a 0 b 0 TLINE Loss=0", "T1 a 0 b 0 Td=5.054n Z0=50"])
@pytest.mark.parametrize("end, level", [("1G", 1), ("50", 0.5), ("1m", 0), ("150", 0.75)])
def test_reflection(logic_sim, line, end, level):
    """1 m at 0.66 c takes 5.05 ns. The wave of 0.5 V comes back after twice that."""
    s = run(f"V1 s 0 PULSE(0 1 1n 0.1n 0.1n 1)\nR1 s a 50\n{line}\nR2 b 0 {end}\n.tran 0 30n 0 0.05n",
            "TLINE")
    a, b = s["v(a)"], s["v(b)"]
    assert np.interp([2e-9, 11e-9], a.t, a.y) == pytest.approx(0.5, abs=2e-3)
    assert np.interp([12e-9, 29e-9], a.t, a.y) == pytest.approx(level, abs=5e-3)
    assert np.interp([5.9e-9, 6.3e-9], b.t, b.y) == pytest.approx([0, level], abs=5e-3)


# gain-bandwidth (MHz), slew rate (V/us), supply, current of one amplifier (mA),
# load (Ohm) and how far the output then stays away from the upper rail (V): datasheets
OP_AMPS = {
    "OPA365": (50, 25, 5.5, 4.6, 10e3, 0.010), "OPA320": (20, 10, 5.5, 1.5, 2e3, 0.025),
    "OPA333": (0.35, 0.16, 5.5, 0.017, 10e3, 0.030), "OPA340": (5.5, 6, 5, 0.75, 2e3, 0.040),
    "OPA350": (38, 22, 5, 5.2, 1e3, 0.025), "OPA388": (10, 5, 5.5, 1.9, 2e3, 0.035),
    "TLV9062": (10, 6.5, 5.5, 0.538, 2e3, 0.060), "LMV358": (1, 1, 5, 0.105, 2e3, 0.040),
    "OPA192": (10, 20, 36, 1, 2e3, 0.430), "OPA189": (14, 20, 36, 1.3, 2e3, 0.080),
    "OPA134": (8, 20, 30, 4, 2e3, 1.5), "OPA627": (45, 150, 30, 7, 1e3, 2.7),
    "OPA1612": (40, 27, 36, 3.6, 2e3, 0.6), "NE5532": (12, 5, 30, 3, 2e3, 2.2),
    "LM324": (1.2, 0.5, 5, 0.24, 10e3, 1.4), "LM741": (1, 0.5, 30, 1.7, 2e3, 1.6),
    "LM833": (16, 7, 30, 2.05, 10e3, 0.9), "NE5534": (10, 6, 30, 4, 600, 2),
    "OP07": (0.6, 0.3, 30, 2.7, 2e3, 2.2), "OP27": (8, 2.8, 30, 3, 2e3, 1.2),
    "LM318": (15, 70, 30, 5, 2e3, 2), "LM7171": (200, 4100, 30, 6.5, 1e3, 1.7),
    "RC4558": (4, 2.2, 30, 1.25, 2e3, 1.2), "TLC272": (4.5, 21, 10, 0.56, 10e3, 0.06),
    "TLV2372": (3, 2.4, 15, 0.55, 2e3, 0.2), "LMC6482": (1.5, 1.3, 15, 0.65, 2e3, 0.3),
    "TLV9002": (1, 2, 5.5, 0.06, 2e3, 0.035), "TLV9301": (1, 3, 40, 0.15, 2e3, 0.25),
    "OPA277": (1, 0.8, 30, 0.79, 10e3, 1.2), "OPA330": (0.35, 0.16, 5.5, 0.021, 10e3, 0.03)}


@pytest.mark.parametrize("name", OP_AMPS)
def test_op_amps_have_the_values_of_the_datasheet(logic_sim, name):
    gbw, slew, supply, current, load, rail = OP_AMPS[name]
    half = supply / 2
    pins = f"Vp p 0 {half}\nVn n 0 {-half}\n"
    # the gain at a hundredth of the gain-bandwidth is 100
    ac = run(f"{pins}V1 a 0 0 AC 1\nL1 o m 1k\nC1 m 0 1k\nX1 a m p n o {name}\n"
             f".ac lin 1 {gbw * 1e4} {gbw * 1e4}", name)
    assert abs(ac["v(o)"].y[0]) == pytest.approx(100, rel=0.05)

    # the slew rate needs a step that is large enough
    step = supply / (3 if slew / gbw > 4 else 8)
    time = 2 * step / slew * 1e-6 + 20 / (gbw * 1e6)
    fine = min(time / 200, step / (slew * 1e6) / 50)        # enough points on the edge
    s = run(f"{pins}V1 a 0 PULSE({-step} {step} {time} 1n 1n 1 2)\nX1 a o p n o {name}\n"
            f"R1 o 0 1Meg\n.tran 0 {4 * time} 0 {fine}", name)
    t, y = s["v(o)"].t, s["v(o)"].y
    assert y[0] == pytest.approx(-step, abs=0.002) and y[-1] == pytest.approx(step, abs=0.002)
    edge = slice(np.argmax(y > -step * 0.9), np.argmax(y > step * 0.9))
    rise = np.interp(step / 4, y[edge], t[edge]) - np.interp(-step / 4, y[edge], t[edge])
    assert step / 2 / rise == pytest.approx(slew * 1e6, rel=0.05)
    assert -s["i(vn)"].y[0] == pytest.approx(-current * 1e-3, rel=0.1, abs=1e-5)

    s = run(f"{pins}V1 a 0 1\nX1 a 0 p n o {name}\nR1 o 0 {load}\n.tran 1m", name)
    assert half - last(s, "v(o)") == pytest.approx(rail, rel=0.35, abs=0.003)


def test_lm393(logic_sim):
    s = run("Vp p 0 5\nVr r 0 2.5\nV1 a 0 2.4\nX1 a r p 0 o LM393\nI1 0 o 4m\n.tran 1m", "LM393")
    assert last(s, "v(o)") == pytest.approx(0.11, abs=0.03)


def test_opa365_as_a_buffer_for_a_fast_signal(logic_sim):
    s = run("Vp p 0 5\nV1 a 0 SINE(2.5 1 1Meg)\nX1 a o p 0 o OPA365\nR1 o 0 1k\n.tran 5u", "OPA365")
    late = s["v(o)"].t > 2e-6
    assert np.ptp(s["v(o)"].y[late]) == pytest.approx(2, abs=0.04)
