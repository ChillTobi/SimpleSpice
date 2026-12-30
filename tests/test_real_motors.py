"""Motors as they are sold turn as fast and pull as hard as their data say."""
import re

import numpy as np
import pytest
from test_logic import EXAMPLES

from simplespice.library import library
from simplespice.schematic import Schematic
from simplespice.simulate import simulate

PARTS = [p for p in library().parts.values() if p.specs or p.category == "Sensors"]


def of(*kinds):
    return pytest.mark.parametrize("part", [p for p in PARTS if p.kind in kinds], ids=lambda p: p.id)


def run(circuit, *models):
    return simulate(f"test\n{circuit}\n{library().models_for(list(models))}\n.end")


def mean(result, name, start, stop=1e9):
    y = result[name]
    return y.y[(y.t >= start) & (y.t <= stop)].mean()


@of("DC motor", "Gear motor")
def test_dc_motor(logic_sim, part):
    volts, rpm, idle, stall, torque = (
        part.specs[k] for k in ("Vmot", "Nmot", "Inl", "Istall", "Tstall"))
    s = run(f"V1 a 0 {volts}\nX1 a 0 n s t {part.id}\n.tran 1.5", part.id)
    assert not s.warnings
    assert mean(s, "v(n)", 1.3) * 1e3 == pytest.approx(rpm, rel=0.05)
    assert -mean(s, "i(v1)", 1.3) == pytest.approx(idle, rel=0.15)
    # held at 2 % of the speed. The makers calculate the stall torque from a turning motor, too
    s = run(f"V1 a 0 {volts}\nX1 a 0 n s t {part.id}\nV2 s 0 {0.02 * rpm * 0.10472}\n.tran 50m", part.id)
    assert -mean(s, "i(v1)", 0.02) == pytest.approx(0.98 * stall, rel=0.12)
    assert mean(s, "i(v2)", 0.02) == pytest.approx(0.98 * torque, rel=0.2)


@of("Stepper motor")
def test_stepper_holds(logic_sim, part):
    amps, torque = part.specs["Iph"], part.specs["Thold"]
    for load, holds in ((0.85, True), (1.25, False)):
        s = run(f"I1 0 a {amps}\nI2 0 b {amps}\nX1 a 0 b 0 n p s t {part.id}\nR1 s 0 {50 / torque}\n"
                f"I3 0 s PWL(0 0 .2 {load * torque})\n.tran .3", part.id)
        assert (abs(s["v(p)"].y[-1]) < 3) == holds
    s = run(f"V1 a 0 {amps * part.specs['Rph']}\nX1 a 0 b 0 n p s t {part.id}\nR1 b 0 1k\n.tran .1",
            part.id)
    assert -s["i(v1)"].y[-1] == pytest.approx(amps, rel=0.05)


@of("Brushless motor")
def test_brushless_voltage(logic_sim, part):
    """Turned from outside, the voltage between two phases shows how fast it is per volt."""
    volts, rpm = part.specs["Vmot"], part.specs["Nmot"]
    poles = int(re.search(r"(\d+) poles", part.info)[1])
    s = run(f"X1 u v w a b c n s t {part.id}\nR1 u 0 1Meg\nR2 v 0 1Meg\nR3 w 0 1Meg\n"
            f"V2 s 0 {rpm * 0.10472}\n.tran {480 / rpm / poles}", part.id)
    between = s["v(u)"].y - np.interp(s["v(u)"].t, s["v(v)"].t, s["v(v)"].y)
    assert np.abs(between).max() == pytest.approx(volts, rel=0.12)
    s = run(f"V1 u v {volts / 100}\nR1 v 0 1m\nR2 w 0 1Meg\nX1 u v w a b c n s t {part.id}\nV2 s 0 0\n"
            ".tran 50m", part.id)
    assert volts / 100 / -s["i(v1)"].y[-1] == pytest.approx(part.specs["Rph"], rel=0.1)


BYJ = ("V1 v 0 5\nX1 v a b c d n pos s t M28BYJ48\n"
       "X2 i1 a v 0 ULN2003A\nX3 i2 b v 0 ULN2003A\nX4 i3 c v 0 ULN2003A\nX5 i4 d v 0 ULN2003A\n")


def steps(rate, order="1234"):
    """Two windings at a time, the usual full steps."""
    t = 1 / rate
    starts = [f"5 0 {t + 2e-4}"] + [f"0 5 {n * t + 2e-4}" for n in range(3)]
    return "".join(f"V{n} i{pin} 0 PULSE({start} 1u 1u {2 * t - 2e-6} {4 * t})\n"
                   for n, (pin, start) in enumerate(zip(order, starts), 2))


def test_28byj48(logic_sim):
    models = "M28BYJ48", "ULN2003A"
    # 2038 full steps are one turn: 100 of them in half a second are 17.7 degrees
    s = run(BYJ + steps(200) + ".tran .5", *models)
    forward = s["v(pos)"].y[-1]
    assert abs(forward) == pytest.approx(100 * 360 / 2038, rel=0.05)
    s = run(BYJ + steps(200, "4321") + ".tran .5", *models)
    assert s["v(pos)"].y[-1] == pytest.approx(-forward, rel=0.1)
    s = run(BYJ + steps(500) + ".tran .2", *models)
    assert s["v(pos)"].y[-1] == pytest.approx(forward, rel=0.05)
    s = run(BYJ + steps(3000) + ".tran .3", *models)                # far too fast, it only hums
    assert abs(s["v(pos)"].y[-1]) < 0.3 * 900 * 360 / 2038
    s = run("V1 v 0 5\nX1 v 0 b c d n pos s t M28BYJ48\nR1 b v 1Meg\nR2 c v 1Meg\nR3 d v 1Meg\n.tran .1",
            *models)
    assert -s["i(v1)"].y[-1] == pytest.approx(0.1, rel=0.03)


@of("LED")
def test_led(logic_sim, part):
    volts, amps = map(float, re.search(r"([\d.]+) V at ([\d.]+)", part.info).groups())
    amps *= 1e-3 if re.search(r"V at [\d.]+ mA", part.info) else 1
    letter = "D" if library().models[part.id.lower()].startswith(".model") else "X"
    s = run(f"I1 0 a {amps}\n{letter}1 a 0 {part.id}\n.tran 1u", part.id)
    assert s["v(a)"].y[-1] == pytest.approx(volts, rel=0.06)


@pytest.mark.parametrize("name, cold, warm", [
    ("MCP9700", 0.1, 1.5), ("MCP9701", None, 2.35), ("LM50", 0.1, 1.5), ("LM60", 0.174, 1.049),
    ("LM61", 0.2, 1.6), ("LMT86", 2.539, 1.013), ("TMP35", None, 1.0), ("TMP37", None, 2.0)])
def test_temperature_sensor(logic_sim, name, cold, warm):
    for celsius, volts in ((-40, cold), (100, warm)):
        if volts is not None:
            s = run(f"V1 v 0 5\nX1 v o 0 {name}\nR1 o 0 1Meg\n.temp {celsius}\n.tran 1m", name)
            assert s["v(o)"].y[-1] == pytest.approx(volts, abs=0.02)


@pytest.mark.parametrize("name, slope", [("SS49E", 14), ("SS495A", 31.25), ("DRV5055A1", 100),
                                         ("DRV5055A2", 50), ("DRV5055A3", 25), ("DRV5055A4", 12.5)])
def test_linear_hall_sensor(logic_sim, name, slope):
    for field in (-10, 0, 10):
        s = run(f"V1 v 0 5\nX1 v o 0 {name} Field={field}\nR1 o 0 10k\n.tran 1m", name)
        assert s["v(o)"].y[-1] == pytest.approx(2.5 + field * slope / 1e3, abs=0.02)


@pytest.mark.parametrize("name, on, off", [("A3144", 10, 6), ("US5881", 22, 17), ("US1881", 5, -5)])
def test_hall_switch(logic_sim, name, on, off):
    s = run(f"V1 v 0 12\nX1 v o 0 b {name}\nV2 b 0 SIN(0 40 10)\nR1 v o 10k\n.tran 200m", name)
    y = s["v(o)"]
    field = 40 * np.sin(2 * np.pi * 10 * y.t)
    low = y.y < 6
    second = y.t > 0.1
    change = np.flatnonzero(np.diff(low.astype(int)) * second[1:])
    assert len(change) == 2
    for k in change:
        assert field[k] == pytest.approx(off if low[k] else on, abs=1.5)


@pytest.mark.parametrize("name, current", [("BPW34", 50e-6), ("SFH203", 80e-6), ("BPW21", 10e-6),
                                           ("SFH213", 135e-6)])
def test_photodiode(logic_sim, name, current):
    s = run(f"V1 v 0 5\nX1 0 a {name} Light=2\nR1 v a 1k\n.tran 1m", name)
    assert (5 - s["v(a)"].y[-1]) / 1e3 == pytest.approx(2 * current, rel=0.03)
    s = run(f"X1 a 0 {name} Light=1\nR1 a 0 10Meg\n.tran 100m", name)          # as a small solar cell
    assert 0.2 < s["v(a)"].y[-1] < 0.6


@of("Battery")
def test_battery(logic_sim, part):
    volts, ohms = part.specs["Vbat"], part.specs["Ri"]
    s = run(f"X1 p 0 {part.id}\nR1 p 0 {ohms}\n.tran 1m", part.id)
    assert s["v(p)"].y[-1] == pytest.approx(volts / 2, rel=0.01)


# -- motors as generators -------------------------------------------------------------------

def test_dc_motor_as_generator(logic_sim):
    """Turned from outside, it gives the voltage of its speed, and power to a load."""
    circuit = "X1 s SPEEDDRIVE N=12000 Tmax=2 {}\nX2 a 0 n s t RS_775WC_8514\nR1 a 0 {}\n.tran 200m"
    models = "SPEEDDRIVE", "RS_775WC_8514"
    circuit = circuit.replace("X1 s ", "X1 s c ")
    volts = {x: mean(run(circuit.format(f"Set={x}", "100k"), *models), "v(a)", 0.1)
             for x in (1, 0.5, -1)}
    assert volts[1] == pytest.approx(12000 / 19500 * 18 * (1 - 2.7 / 130), rel=0.03)
    assert volts[0.5] == pytest.approx(volts[1] / 2, rel=0.03)
    assert volts[-1] == pytest.approx(-volts[1], rel=0.03)
    s = run(circuit.format("", 2), *models)
    electric = mean(s, "v(a)", 0.1) ** 2 / 2
    shaft, motor = mean(s, "p(x1)", 0.1), mean(s, "p(x2)", 0.1)
    assert mean(s, "v(n)", 0.1) == pytest.approx(12, rel=0.02)
    assert 0.6 < electric / -shaft < 0.95                      # friction and copper take the rest
    assert shaft + motor + electric == pytest.approx(0, abs=0.03 * electric)
    # a drive that is too weak gets slower, and pushes with Tmax
    s = run(circuit.format("", 0.1).replace("Tmax=2", "Tmax=.3"), *models)
    assert 7 < mean(s, "v(n)", 0.1) < 9.5
    assert -mean(s, "p(x1)", 0.1) == pytest.approx(0.3 * mean(s, "v(s)", 0.1), rel=0.03)


def test_power_without_ground_at_the_motor(logic_sim):
    """As in an H-bridge: what the supply gives arrives in the motor and at the drive."""
    s = run("V1 a b 12\nR1 b 0 1Meg\nX1 a b n s t RS_555VC_3267\nX2 s c SPEEDDRIVE N=1500\n.tran .2",
            "RS_555VC_3267", "SPEEDDRIVE")
    parts = [mean(s, n, 0.1) for n in ("p(v1)", "p(x1)", "p(x2)")]
    assert parts[0] < -20 and parts[2] > 5
    assert sum(parts) == pytest.approx(0, abs=0.02 * -parts[0])


def test_drive_against_a_motor(logic_sim):
    """A motor that is turned faster than its supply wants it charges the supply."""
    circuit = "V1 a 0 12\nX1 a 0 n s t MOTOR\nX2 s c SPEEDDRIVE N={}\n.tran .3"
    slow, fast = (mean(run(circuit.format(n), "MOTOR", "SPEEDDRIVE"), "i(v1)", 0.2)
                  for n in (4000, 6500))
    assert slow < -0.3 and fast > 0.3


@pytest.mark.parametrize("name, volts, rpm", [("GM37D_50", 6, 200), ("GEARMOTOR", 6, 200)])
def test_gear_motor_as_generator(logic_sim, name, volts, rpm):
    """The drive turns the slow shaft, the motor behind the gearbox turns fast."""
    s = run(f"X1 s c SPEEDDRIVE N={rpm / 2} Tmax=20\nX2 a 0 n s t {name}\nR1 a 0 10k\n.tran 200m",
            name, "SPEEDDRIVE")
    assert mean(s, "v(a)", 0.1) == pytest.approx(volts, rel=0.06)


def test_brushless_motor_as_generator(logic_sim):
    s = run("X1 s c SPEEDDRIVE N=4800 Tmax=2\nX2 u v w a b c2 n s t B57BLS\nD1 u p DX\nD2 v p DX\n"
            "D3 w p DX\nD4 0 u DX\nD5 0 v DX\nD6 0 w DX\n.model DX D(Is=1u N=1 Rs=10m)\n"
            "C1 p 0 470u\nR1 p 0 10\n.tran 60m", "SPEEDDRIVE", "B57BLS")
    assert 20 < mean(s, "v(p)", 0.04) < 24
    assert 0.65 < mean(s, "v(p)", 0.04) ** 2 / 10 / -mean(s, "p(x1)", 0.04) < 1


def test_generator_example(logic_sim):
    net = Schematic.parse((EXAMPLES / "generator.asc").read_text()).netlist()
    result = simulate(net.text)
    assert not net.warnings and not result.warnings
    assert result["v(dc)"].y[-1] == pytest.approx(21, rel=0.1)


def test_wind_turbine(logic_sim):
    """Without a load the tips run at 2 TSR. At TSR it takes Cp of the power of the wind."""
    free = run("X1 s v WINDTURBINE J=.001\n.tran 5", "WINDTURBINE")["v(s)"].y[-1]
    assert free == pytest.approx(2 * 6 * 8 / 0.6, rel=0.02)
    for wind in (4, 8):
        w = 6 * wind / 0.6
        s = run(f"X1 s v WINDTURBINE\nV1 v 0 {wind}\nV2 s 0 {w}\n.tran 10m", "WINDTURBINE")
        area = np.pi * 0.6 ** 2
        assert s["i(v2)"].y[-1] * w == pytest.approx(0.35 * 0.6 * area * wind ** 3, rel=0.02)
