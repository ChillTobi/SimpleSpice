"""Motors, their drivers and loads, and pulses that ngspice alone would leave out."""

import numpy as np
import pytest
from test_library import last, run

from simplespice.schematic import Schematic
from simplespice.simulate import simulate

RAD = 104.719755            # rad/s in 1000 rpm
DC = "V1 a 0 {}\nX1 a 0 n s t MOTOR {}\n"
BLDC = "V1 vm 0 24\nX1 vm 0 sp dir h1 h2 h3 u v w BLDCDRV {}\nX2 u v w h1 h2 h3 n s t BLDC {}\n"
STEP = ("V1 vm 0 24\nV2 st 0 PULSE(0 3.3 1m 10n 10n 5u {} {})\nX1 vm 0 st dir en a b c d STEPDRV {}\n"
        "X2 a b c d n pos s t STEPPER\n")


def at(signals, name, time):
    return float(np.interp(time, signals[name].t, signals[name].y))


def end(signals, name, part=0.2):
    """The mean value over the last part of the time."""
    t, y = signals[name].t, signals[name].y
    grid = np.linspace(t[-1] * (1 - part), t[-1], 20001)
    return float(np.interp(grid, t, y).mean())


def test_dc_motor_has_its_rated_values(logic_sim):
    s = run(DC.format(12, "") + ".tran 1", "MOTOR")
    assert at(s, "v(n)", 0) == pytest.approx(0, abs=1e-3)               # starts from standstill
    assert last(s, "v(n)") == pytest.approx(5, rel=0.01)
    i = -s["i(v1)"].y
    assert i.max() == pytest.approx(3, rel=0.03) and end(s, "i(v1)") == pytest.approx(-0.1, rel=0.05)
    assert last(s, "v(s)") == pytest.approx(last(s, "v(n)") * RAD, rel=1e-3)
    s = run(DC.format(-12, "") + ".tran 1", "MOTOR")
    assert last(s, "v(n)") == pytest.approx(-5, rel=0.01)


@pytest.mark.parametrize("poles, segments", [(2, 3), (2, 5), (4, 12), (6, 9), (4, 10), (8, 12)])
def test_ripple_follows_the_poles(logic_sim, poles, segments):
    s = run(DC.format(12, f"Poles={poles} Seg={segments}") + ".tran .5", "MOTOR")
    grid = np.linspace(0.4, 0.5, 20001)
    i = np.interp(grid, s["i(v1)"].t, s["i(v1)"].y)
    i -= np.polyval(np.polyfit(grid, i, 2), grid)
    lines = np.abs(np.fft.rfft(i * np.hanning(len(i))))
    per_turn = np.argmax(lines) / 0.1 / (at(s, "v(n)", 0.45) * 1000 / 60)
    assert per_turn == pytest.approx(np.lcm(poles, segments), rel=0.03)


def test_size_of_the_ripple(logic_sim):
    s = run(DC.format(12, "Seg=3") + ".tran .5", "MOTOR")
    i = s["i(v1)"].y[s["i(v1)"].t > 0.45]
    speed = last(s, "v(n)") * RAD
    voltage = (1 - np.cos(np.pi / 6)) / 2 * 11.6 / (5 * RAD) * speed
    assert np.ptp(i) == pytest.approx(2 * voltage / abs(4 + 6j * speed * 1e-3), rel=0.1)
    s = run(DC.format(12, "Ripple=0") + ".tran .5", "MOTOR")
    assert np.ptp(s["i(v1)"].y[s["i(v1)"].t > 0.49]) < 0.01


def test_saturation(logic_sim):
    """Held still, the torque grows less than the current. 10 % are lost at Isat."""
    def torque(amps, options=""):
        s = run(f"I1 0 a {amps}\nX1 a 0 n s t MOTOR Friction=0 I0=1u {options}\nV1 s 0 0\n.tran 1m",
                "MOTOR")
        return last(s, "i(v1)")
    small = torque(0.1)
    assert torque(5) / 50 / small == pytest.approx(0.9, abs=0.01)
    assert torque(20) / 200 / small < 0.6
    assert torque(5, "Isat=1000") / 50 / small == pytest.approx(1, abs=0.01)


def test_heating(logic_sim):
    s = run(DC.format(4, "Tth=.1") + "V2 s 0 0\n.tran 1", "MOTOR")      # stalled at 1 A
    amps, hot = -last(s, "i(v1)"), last(s, "v(t)")
    assert hot == pytest.approx(27 + 15 * 4 * amps, rel=0.01) and hot > 70
    assert amps == pytest.approx(1 / (1 + 0.0039 * (hot - 25)), rel=0.01)       # copper
    s = run(DC.format(0, "Rise=60") + ".tran 1", "MOTOR")
    assert at(s, "v(t)", 0.01) == pytest.approx(87, abs=0.1)


@pytest.mark.parametrize("amps", [0.0934, 1.07, 2.953, 3.031, 5.21, 19.3])
@pytest.mark.parametrize("held", ["V9 s 0 0\n", ""])
def test_current_sources_at_the_motor(logic_sim, amps, held):
    s = run(f"I1 0 a {amps}\nX1 a 0 n s t MOTOR\n{held}.tran 1m", "MOTOR")
    assert last(s, "v(a)") >= 0.99 * 4 * amps
    s = run(f"I1 0 a {amps}\nI2 0 b {-amps / 3}\nX1 a 0 b 0 n q s t STEPPER\n{held}.tran 1m", "STEPPER")
    assert abs(last(s, "v(a)")) < 100 * amps


def test_friction(logic_sim):
    """It takes more to get going than to keep turning."""
    limit = 0.02215 * 0.1 * 0.7                 # Nm, the dry part of the friction at I0
    for torque, turns in ((1.4, False), (1.6, True)):
        s = run(f"V1 a 0 0\nR1 a b 1G\nX1 b 0 n s t MOTOR\nI1 0 s {torque * limit}\n.tran .5", "MOTOR")
        assert (last(s, "v(s)") > 10) == turns
    assert last(run(DC.format(12, "Friction=30m") + ".tran 1", "MOTOR"), "v(n)") < 3
    # what grows with the speed: without a supply it still slows down faster at first
    s = run("X1 a b n s t MOTOR Visc=1\nR1 a 0 1G\nR2 b 0 1G\nI1 0 s PULSE(0 .1 0 1u 1u 50m 9)\n.tran 4",
            "MOTOR")
    assert at(s, "v(n)", 0.1) - at(s, "v(n)", 0.6) > 1.5 * (at(s, "v(n)", 3) - at(s, "v(n)", 3.5))


def test_torque_is_set_from_outside(logic_sim):
    circuit = DC.format(12, "") + "V2 l 0 {}\nX2 s l TORQUE Tmax=40m\n.tran 1"
    speed = {x: last(run(circuit.format(x), "MOTOR", "TORQUE"), "v(n)") for x in (0, 0.5, 1, 2)}
    assert speed[0] == pytest.approx(5, rel=0.01) and speed[0] > speed[0.5] + 1 > speed[1] + 2
    assert speed[2] == pytest.approx(speed[1], rel=0.01)                # 1 is the most
    s = run(circuit.format(0.5), "MOTOR", "TORQUE")
    assert end(s, "i(v1)") == pytest.approx(-(20e-3 / 0.02215 + 0.1), rel=0.05)
    s = run(DC.format(0, "") + "X2 s l TORQUE Tmax=40m Drive=1\n.tran 1", "MOTOR", "TORQUE")
    assert last(s, "v(n)") < -0.5               # open: half of it, and it drives the motor


def test_fan_and_flywheel(logic_sim):
    s = run(DC.format(12, "") + "X2 s FAN T=30m N=4000 J=1u\n.tran 1", "MOTOR", "FAN")
    torque = 30e-3 * (last(s, "v(n)") / 4) ** 2
    assert end(s, "i(v1)") == pytest.approx(-(torque / 0.02215 + 0.095), rel=0.05)
    alone = run(DC.format(12, "") + ".tran .1", "MOTOR")
    heavy = run(DC.format(12, "") + "X2 s FLYWHEEL J=50u\n.tran .1", "MOTOR", "FLYWHEEL")
    assert last(heavy, "v(n)") < 0.5 * last(alone, "v(n)")


def test_gear_and_weight(logic_sim):
    s = run(DC.format("PWL(0 12 1 12 1.01 0)", "") + "X2 s o GEAR Ratio=20 Eff=0.8\n"
            "X3 o h WEIGHT M=2 R=10m\n.tran 3", "MOTOR", "GEAR", "WEIGHT")
    assert at(s, "v(o)", 0.9) == pytest.approx(at(s, "v(s)", 0.9) / 20, rel=1e-3)
    amps = -np.interp(np.linspace(0.8, 1, 2001), s["i(v1)"].t, s["i(v1)"].y).mean()
    assert amps == pytest.approx(2 * 9.81 * 0.01 / 20 / 0.8 / 0.02215 + 0.1, rel=0.05)
    lifted = at(s, "v(h)", 1.0)
    assert lifted == pytest.approx(0.01 * at(s, "v(o)", 0.9) * 0.9, rel=0.15)
    assert last(s, "v(h)") < lifted             # without a supply it goes down again


@pytest.mark.parametrize("sine", [0, 1])
def test_brushless_motor(logic_sim, sine):
    s = run(BLDC.format("", f"Sine={sine}") + "V3 l 0 PULSE(0 1 60m 1u 1u 1 2)\nX3 s l TORQUE Tmax=.1\n"
            ".tran 110m", "BLDC", "BLDCDRV", "TORQUE")
    assert at(s, "v(n)", 0.059) == pytest.approx(4, rel=0.06)
    out = 0.1 * end(s, "v(s)")
    assert 0.75 < out / (-24 * end(s, "i(v1)")) < 1          # the efficiency


def test_brushless_motor_turns_backwards_and_slower(logic_sim):
    s = run(BLDC.format("Speed=.5", "") + "V3 dir 0 5\n.tran 60m", "BLDC", "BLDCDRV")
    assert last(s, "v(n)") == pytest.approx(-2, rel=0.08)


@pytest.mark.parametrize("period, count, options, angle", [
    ("4m", 25, "", 45), ("1m", 50, "", 90), ("400u", 100, "Micro=4", 45), ("10m", 8, "", 14.4)])
def test_stepper_does_not_lose_steps(logic_sim, period, count, options, angle):
    stop = {"4m": ".14", "1m": ".08", "400u": ".07", "10m": ".12"}[period]
    s = run(STEP.format(period, count, options) + f".tran {stop}", "STEPPER", "STEPDRV")
    assert last(s, "v(pos)") == pytest.approx(angle, abs=0.6)


def test_stepper_stalls_and_turns_backwards(logic_sim):
    s = run(STEP.format("100u", 300, "") + ".tran .05", "STEPPER", "STEPDRV")
    assert abs(last(s, "v(pos)")) < 100                     # 540 degrees would be too fast
    s = run(STEP.format("2m", 10, "") + "V3 dir 0 5\n.tran .05", "STEPPER", "STEPDRV")
    assert last(s, "v(pos)") == pytest.approx(-18, abs=0.6)


def test_holding_torque(logic_sim):
    """At rated current in both windings, 0.4 Nm. With one of them alone, 1 / sqrt(2) of it."""
    for torque, holds in ((0.25, True), (0.32, False)):
        s = run("V1 vm 0 24\nX1 vm 0 0 dir en a b c d STEPDRV\nX2 a b c d n pos s t STEPPER\n"
                f"I1 0 s PWL(0 0 50m {torque})\n.tran 60m", "STEPPER", "STEPDRV")
        assert (abs(last(s, "v(pos)")) < 2) == holds


def test_power_of_motor_and_load(logic_sim):
    """What the supply gives arrives in the motor and at its load."""
    s = run(DC.format(12, "") + "X2 s FAN T=30m N=4000 J=1u\n.tran 1", "MOTOR", "FAN")
    parts = {n: end(s, n) for n in ("p(v1)", "p(x1)", "p(x2)")}
    fan = 30e-3 * (last(s, "v(n)") / 4) ** 2 * last(s, "v(s)")
    assert parts["p(x2)"] == pytest.approx(fan, rel=0.02)
    assert sum(parts.values()) == pytest.approx(0, abs=0.02 * -parts["p(v1)"])


@pytest.mark.parametrize("source, extra", [
    ("PULSE(0 5 1m 10n 10n 5u 200u 50)", ""), ("PULSE(0 5 1m 10n 10n 5u 200u 50)", "C1 b 0 1n\n"),
    ("PULSE(0 5 1.1m 1n 1n 100n 1.3m 50)", "")])
@pytest.mark.parametrize("stop", ["70m", "150m", "1"])
def test_no_pulse_is_left_out(source, extra, stop, logic_sim):
    s = run(f"V1 a 0 {source}\nR1 a b 1k\nR2 b 0 1k\n{extra}.tran {stop}")
    assert (np.diff((s["v(a)"].y > 2.5).astype(int)) > 0).sum() == 50


def test_no_pulse_is_left_out_inside_of_parts(logic_sim):
    s = run("X1 a 0 SUB F=1k\nR2 a 0 1k\n.subckt SUB x y params: F=1\nX2 x y IN F={F}\n.ends\n"
            ".subckt IN x y params: F=1\nVs x y PULSE(0 5 1u 10n 10n {0.001/F} {1/F})\n.ends\n.tran .5")
    assert (np.diff((s["v(a)"].y > 2.5).astype(int)) > 0).sum() == 500
    points = " ".join(f"{k}m 0 {k}.00001m 3 {k}.001m 3 {k}.00101m 0" for k in range(1, 101))
    s = run(f"V1 a 0 PWL(0 0 {points})\nR1 a 0 1k\n.tran 2")
    assert (np.diff((s["v(a)"].y > 1.5).astype(int)) > 0).sum() == 100


@pytest.mark.parametrize("name", ["motor_driver", "brushless_motor", "stepper_motor"])
def test_examples(logic_sim, name):
    from test_logic import EXAMPLES
    net = Schematic.parse((EXAMPLES / f"{name}.asc").read_text()).netlist()
    result = simulate(net.text)
    assert not net.warnings and not result.warnings
