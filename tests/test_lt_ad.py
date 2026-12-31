"""The parts of Linear Technology and Analog Devices do what their description says."""

import numpy as np
import pytest

from simplespice.library import library
from simplespice.simulate import simulate

PARTS = [p for p in library().parts.values() if p.kind and p.specs]


def of(*kinds):
    return pytest.mark.parametrize("part", [p for p in PARTS if p.kind in kinds], ids=lambda p: p.id)


def run(net, *models):
    result = simulate(f"t\n{net}\n{library().models_for(list(models))}\n.end")
    return {s.name.lower(): s for s in result.signals}


def last(signals, name):
    return float(signals[name].y[-1])


def feedback(part, vin, volts, load, extra=""):
    ratio = volts / part.specs["Vout"] - 1
    s = run(f"V1 in 0 PWL(0 0 1m {vin})\nX1 in 0 out fb en {part.value}\nR1 out fb {ratio * 10}k\n"
            f"R2 fb 0 10k\nC1 out 0 10u\nRL out 0 {load}\n{extra}\n.tran 20m", part.value)
    return last(s, "v(out)")


@of("Regulator with feedback input", "Regulator with feedback input, negative")
def test_regulator_with_feedback_input(logic_sim, part):
    sign, specs = -1 if "negative" in part.kind else 1, part.specs
    volts = 2.5 if specs["Vinmax"] < 15 and specs["Vout"] < 2 else 5
    enough = min(volts + 2, specs["Vinmax"])
    load = volts / specs["Iout"]
    assert sign * feedback(part, sign * enough, volts, load) == pytest.approx(volts, rel=0.02)
    lost = volts - sign * feedback(part, sign * volts, volts, load)
    assert lost == pytest.approx(specs["Vdrop"], rel=0.35, abs=0.03)
    short = sign * feedback(part, sign * enough, volts, 1e-3) / 1e-3    # the current limit
    assert 1 < short / specs["Iout"] < 3.6
    off = feedback(part, sign * enough, volts, load, "V2 en 0 0")
    assert abs(off) < 0.05


def set_regulator(part, vin, volts, load, extra=""):
    amps = float(part.info.split("OUT = ")[-1].split(" uA")[0].lstrip("-")) * 1e-6
    if part.id == "LT3092":
        amps = 10e-6
    pins = {"setreg3": "in set out", "setreg4": "in ctl set out"}.get(part.symbol, "in 0 set out en")
    s = run(f"V1 in 0 PWL(0 0 1m {vin})\nV3 ctl 0 PWL(0 0 1m 12)\nRc ctl 0 1Meg\n"
            f"X1 {pins} {part.value}\nR1 set 0 {volts / amps}\nC1 out 0 10u\nRL out 0 {load}\n"
            f"{extra}\n.tran 20m", part.value)
    return last(s, "v(out)")


@of(*(kind for kind in {p.kind for p in PARTS} if kind.startswith("Regulator set by one resistor")))
def test_regulator_set_by_one_resistor(logic_sim, part):
    sign, specs, volts = -1 if "negative" in part.kind else 1, part.specs, 5
    load = volts / specs["Iout"]
    assert sign * set_regulator(part, sign * 8, volts, load) == pytest.approx(volts, rel=0.01)
    assert sign * set_regulator(part, sign * 8, 1, 1 / specs["Iout"]) == pytest.approx(1, rel=0.02)
    lost = volts - sign * set_regulator(part, sign * volts, volts, load)
    assert lost == pytest.approx(specs["Vdrop"], rel=0.35, abs=0.03)
    short = sign * set_regulator(part, sign * 8, volts, 1e-3) / 1e-3
    assert 1 < short / specs["Iout"] < 2.5
    if part.symbol == "setreg5":
        assert abs(set_regulator(part, sign * 8, volts, load, "V2 en 0 0")) < 0.05


@pytest.mark.parametrize("load", ["I1 out 0 0.2", "I1 out 0 1m", "I1 out 0 PULSE(0 1 1m 1u 1u 1)"])
@pytest.mark.parametrize("vin", ["5", "PWL(0 0 1m 5)", "30"])
def test_lt3080_starts_with_a_current_as_the_load(logic_sim, vin, load):
    """This hung in the operating point."""
    s = run(f"V1 in 0 {vin}\nX1 in in set o1 LT3080\nX2 in in set o2 LT3080\nR1 set 0 165k\n"
            f"R2 o1 out 10m\nR3 o2 out 10m\nC1 out 0 22u\n{load}\n.tran 0 3m 0 10u", "LT3080")
    assert last(s, "v(out)") == pytest.approx(3.3, rel=0.02)


@pytest.mark.parametrize("name", ["LM311", "LT1011"])
def test_comparator_switches_a_pull_up_resistor(logic_sim, name):
    """Falling edges stopped the simulation."""
    s = run(f"V1 p 0 5\nV2 m 0 2\nV3 a 0 PULSE(2.1 1.9 1u 1n 1n 10u 20u)\nX1 a m p 0 o 0 {name}\n"
            f"R1 p o 1k\n.tran 50u", name)
    assert s["v(o)"].y.max() > 4.9 and s["v(o)"].y.min() < 0.3


def test_lt3080_needs_its_control_supply(logic_sim):
    """IN may be 0.35 V above the output, but VCTRL has to be 1.35 V above it."""
    net = ("V1 in 0 8\nV2 ctl 0 {}\nX1 in ctl set out LT3080\n"
           "R1 set 0 500k\nC1 out 0 10u\nRL out 0 10\n.tran 20m")
    assert last(run(net.format(6.6), "LT3080"), "v(out)") == pytest.approx(5, rel=0.02)
    assert last(run(net.format(5.5), "LT3080"), "v(out)") < 4.6


def test_two_lt3080_share_a_load(logic_sim):
    s = run("V1 in 0 8\nX1 in in set o1 LT3080\nX2 in in set o2 LT3080\nR1 set 0 165k\n"
            "V2 o1 out 0\nR2 o2 x 10m\nR3 x out 1u\nR4 o1 y 1G\nC1 out 0 22u\nRL out 0 2.2\n.tran 20m",
            "LT3080")
    assert last(s, "v(out)") == pytest.approx(3.3, rel=0.02)


def test_lt3092_is_a_current_source(logic_sim):
    for volts in (3, 20):
        s = run(f"V1 in 0 {volts}\nX1 in set o LT3092\nR1 set x 20k\nR2 o x 20\nV2 x 0 0\n"
                ".tran 20m", "LT3092")
        assert last(s, "i(v2)") == pytest.approx(10e-3, rel=0.03)


@pytest.mark.parametrize("name, supply, k, x, y", [
    ("AD633", 15, 0.1, 6, -5), ("AD835", 5, 1, 0.8, -0.7)])
def test_multiplier(logic_sim, name, supply, k, x, y):
    s = run(f"V1 p 0 {supply}\nV2 n 0 {-supply}\nV3 a 0 {x}\nV4 b 0 {y}\nV5 z 0 0.2\n"
            f"X1 a 0 b 0 z w p n {name}\nRL w 0 2k\n.tran 100u", name)
    assert last(s, "v(w)") == pytest.approx(k * x * y + 0.2, rel=0.01)


@pytest.mark.parametrize("wave, rms", [("SIN(0 0.7071 1k)", 0.5), ("PULSE(0 1 0 1u 1u 248u 1m)", 0.5)])
def test_ltc1966_gives_the_rms_value(logic_sim, wave, rms):
    s = run(f"V1 v 0 5\nV2 a 0 {wave}\nX1 a 0 out 0 v 0 LTC1966\nC1 out 0 0.1u\n.tran 0 80m 0 20u",
            "LTC1966")
    v = s["v(out)"]
    assert float(np.mean(v.y[v.t > 0.07])) == pytest.approx(rms, rel=0.02)


@pytest.mark.parametrize("name", ["AD590", "AD592"])
def test_temperature_as_a_current(logic_sim, name):
    s = run(f"V1 a 0 5\nX1 a b {name}\nR1 b 0 1k\n.temp 25\n.tran 1m", name)
    assert last(s, "v(b)") == pytest.approx(0.29815, rel=1e-3)


@pytest.mark.parametrize("name", ["LTC6101", "LTC6101HV", "LT6106"])
def test_current_sense_with_current_output(logic_sim, name):
    s = run(f"V1 a 0 24\nR1 a b 0.01\nI1 b 0 5\nR2 a m 100\n"
            f"X1 b m a 0 out {name}\nR3 out 0 4.99k\n.tran 1m", name)
    assert last(s, "v(out)") == pytest.approx(0.05 * 49.9, rel=0.01)


@pytest.mark.parametrize("name, volts", [("LTC4357", 0.025), ("LTC4359", 0.030)])
def test_ideal_diode(logic_sim, name, volts):
    s = run(f"V1 in 0 24\nX1 in out g 0 off {name}\nM1 out g in in IRF540N\n"
            f"C1 out 0 10u\nRL out 0 48\n.tran 30m", name, "IRF540N")
    assert last(s, "v(in)") - last(s, "v(out)") == pytest.approx(volts, rel=0.3)


@pytest.mark.parametrize("key", ["LT1206", "LT1227", "AD811", "AD8001", "AD8009", "ADA4870"])
def test_current_feedback_sets_the_bandwidth(logic_sim, key):
    part = library().parts[key]
    ohms, half = part.info.split("take about ")[1].split(" ")[0], min(part.specs["Vmax"] / 2, 5)
    s = simulate(f"t\nV1 p 0 {max(half, 5.1)}\nV2 n 0 {-max(half, 5.1)}\nV3 a 0 AC 1\n"
                 f"X1 a m p n out {part.value}\n"
                 f"Rf out m {ohms}\nRg m 0 {ohms}\nRL out 0 1k\n.ac dec 40 1Meg 10G\n"
                 f"{library().models_for([part.value])}\n.end")
    v = next(x for x in s.signals if x.name.lower() == "v(out)")
    size = np.abs(v.y)
    corner = v.t[np.argmax(size < size[0] / np.sqrt(2))]
    assert size[0] == pytest.approx(2, rel=0.02)
    assert corner == pytest.approx(part.specs["GBW"], rel=0.45)
