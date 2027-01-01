"""Voltage regulators and references: they do what the datasheet says."""

import numpy as np
import pytest

from simplespice.library import library
from simplespice.simulate import simulate

PARTS = list(library().parts.values())


def of(*kinds):
    return pytest.mark.parametrize("part", [p for p in PARTS if p.kind in kinds and p.specs],
                                   ids=lambda p: p.id)


def run(circuit, value, end="1m"):
    result = simulate(f"t\n{circuit}\n{library().models_for([value])}\n.tran {end}\n.end")
    return {s.name.lower(): s for s in result.signals}


def last(signals, name):
    return float(signals[name].y[-1])


def supplied(part, vin, load):
    """The output, with the load in ohms. Adjustable ones are set to four times their reference."""
    adjustable = part.kind.startswith("Adjustable")
    middle = "a" if adjustable else "0"
    divider = "\nR1 out a 240\nR2 a 0 720" if adjustable else ""
    return run(f"V1 in 0 {vin}\nX1 in {middle} out {part.value}{divider}\nC1 out 0 10u\n"
               f"RL out 0 {load}", part.value)


@of("Voltage regulator", "Adjustable regulator", "Negative regulator", "Adjustable negative regulator")
def test_regulator(logic_sim, part):
    sign = -1 if "egative" in part.kind else 1
    volts = part.specs["Vout"] * (4 if part.kind.startswith("Adjustable") else 1)
    enough = min(volts + 3, part.specs["Vinmax"] - 0.1)
    assert sign * last(supplied(part, sign * enough, 1e6), "v(out)") == pytest.approx(volts, rel=0.02)
    load = volts / part.specs["Iout"]
    loaded = supplied(part, sign * enough, load)
    assert sign * last(loaded, "v(out)") == pytest.approx(volts, rel=0.03)
    # with too little at the input, the dropout voltage is missing at the output; where that is a
    # large part of a low voltage, the load is smaller so that it still draws the full current
    drop = part.specs["Vdrop"]
    least = load if drop < 0.4 * volts else (volts - drop) / part.specs["Iout"]
    low = sign * last(supplied(part, sign * volts, least), "v(out)")
    assert volts - low == pytest.approx(drop, rel=0.35, abs=0.12)
    short = supplied(part, sign * enough, 1e-3)                 # the current limit
    assert 1 < -sign * last(short, "i(v1)") / part.specs["Iout"] < 3.6
    if "Iq" in part.specs:
        idle = supplied(part, sign * enough, 1e9)
        # without the 1 nA per volt that the load of 1 GOhm takes
        assert -sign * last(idle, "i(v1)") - volts / 1e9 == pytest.approx(part.specs["Iq"], rel=0.1)


@of("Series reference")
def test_series_reference(logic_sim, part):
    volts = part.specs["Vout"]
    s = run(f"V1 in 0 {min(volts + 3, part.specs['Vinmax'])}\nX1 in 0 out {part.value}\n"
            f"RL out 0 {volts / 5e-3}\nC1 out 0 1u\n.temp 27 77", part.value)
    assert last(s, "v(out) 27°c") == pytest.approx(volts, rel=1e-3)
    drift = (last(s, "v(out) 77°c") / last(s, "v(out) 27°c") - 1) / 50 * 1e6
    assert drift == pytest.approx(part.specs["TC"], rel=0.1)


@of("Shunt reference")
def test_shunt_reference(logic_sim, part):
    volts, specs = part.specs["Vout"], part.specs
    for amps, close in ((specs["Imin"] * 1.4, 0.004), (1e-3, 0.004), (specs["Imax"], 0.013)):
        s = run(f"I1 0 k {amps}\nX1 0 k {part.value}\nC1 k 0 1n", part.value, "0 50m 40m")
        assert last(s, "v(k)") == pytest.approx(volts, rel=close)
    s = run(f"I1 0 k {specs['Imin'] / 2}\nX1 0 k {part.value}\nC1 k 0 1n", part.value, "0 50m 40m")
    assert last(s, "v(k)") < 0.8 * volts                        # that is not enough for it


@of("Adjustable shunt reference")
def test_adjustable_shunt_reference(logic_sim, part):
    volts = part.specs["Vout"]
    s = run(f"V1 in 0 {volts * 4}\nR1 in k {volts * 2 / 5e-3}\nR2 k r 10k\nR3 r 0 10k\n"
            f"X1 k 0 r {part.value}", part.value, "5m")
    assert last(s, "v(k)") == pytest.approx(2 * volts, rel=0.01)
    # as a comparator: off below the reference, on above it
    s = run(f"V1 in 0 5\nR1 in k 1k\nV2 r 0 PWL(0 0 1m {2 * volts})\nX1 k 0 r {part.value}", part.value)
    v = s["v(k)"]
    assert v.y[v.t < 0.45e-3].min() > 4.6 and v.y[-1] < 2


@pytest.mark.parametrize("name", ["TL431", "TLV431", "TL1431", "ATL431"])
@pytest.mark.parametrize("volts, ohms", [(5, "1k"), (5, "4.7k"), (12, 470), (24, "4.7k")])
def test_shunt_reference_as_comparator(logic_sim, name, volts, ohms):
    """It switches again and again without stopping the simulation."""
    level = library().parts[name].specs["Vout"]
    s = run(f"V1 in 0 {volts}\nR1 in k {ohms}\nV2 r 0 SIN({level} 1 2k)\nX1 k 0 r {name}", name, "2m")
    k = s["v(k)"]
    high, low = (np.interp([(n + part) * 0.5e-3 for n in range(4)], k.t, k.y) for part in (0.75, 0.25))
    assert low.max() < 2 and high.min() > 0.5 * volts


@of("Step-down converter")
def test_step_down_converter(logic_sim, part):
    specs = part.specs
    low = specs["Vinmax"] < 8                               # these work from one battery cell
    volts = specs["Vout"] if specs["Vout"] > 2 else 1.8 if low else 5
    feedback = ("R1 out fb 1m" if specs["Vout"] > 2 else
                f"R1 out fb {volts / specs['Vout'] - 1}k\nR2 fb 0 1k")
    coil = 33e-6 * 150e3 / specs["Fsw"] * 3 / specs["Iout"]
    models = part.value, "SB560"
    # the datasheet of the slow ones asks for 220 uF or more, otherwise the loop oscillates
    smooth = 47e-6 if specs["Fsw"] > 1e5 else 220e-6
    # half an ampere needs longer to charge that much
    end = 1.6e-3 if specs["Fsw"] > 1e5 else 4e-3 if specs["Iout"] > 0.6 else 8e-3
    if specs["Fsw"] > 3e5:                                  # the fast ones need less of both
        smooth = min(max(23e-6 * 3e5 / specs["Fsw"] * specs["Iout"], 4.7e-6), 47e-6)
        end = 480 / specs["Fsw"]
    enable = "0" if "low = on" in part.info else "in"       # the older ones are on when it is low
    result = simulate(
        f"t\nV1 in 0 {3.6 if low else volts * 2 + 2}\nX1 in sw 0 fb {enable} {part.value}\n"
        f"D1 0 sw SB560\nL1 sw out {coil}\n"
        f"C1 out 0 {smooth} Rser=30m\n{feedback}\nRL out 0 {volts / specs['Iout'] * 2}\n"
        f"{library().models_for(models)}\n.tran 0 {end}\n.end")
    out = result["V(out)"]
    late = out.t > 0.88 * end
    assert out.y[late].mean() == pytest.approx(volts, rel=0.03)
    assert np.ptp(out.y[late]) < 0.02 * volts


@pytest.mark.parametrize("name, node, volts", [("VREG", "0", 3.3), ("VREGN", "0", 12)])
def test_generic_ones_are_set(logic_sim, name, node, volts):
    sign = -1 if name == "VREGN" else 1
    s = run(f"V1 in 0 {sign * (volts + 1)}\nX1 in {node} out {name} Vo={volts} Ilim=0.2 Vdo=0.1\n"
            f"RL out 0 {volts / 0.1}\nC1 out 0 1u", name)
    assert sign * last(s, "v(out)") == pytest.approx(volts, rel=0.01)


def test_ground_pin_above_ground(logic_sim):
    """A pin called GND is not the ground of the circuit: 2 V under a 7805 give 7 V."""
    from simplespice.simulate import simulate
    result = simulate("t\nV1 i 0 15\nV2 g 0 2\nX1 i g o LM7805\nC1 o g 1u\nR1 o g 100\n.tran 1m\n"
                      + library().models_for(["LM7805"]) + "\n.end")
    assert float(result["V(o)"].y[-1]) == pytest.approx(7, abs=0.05)
