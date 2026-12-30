"""More transistors, diodes and common chips do what their descriptions say."""

import numpy as np
import pytest

from simplespice.library import library
from simplespice.simulate import simulate


def run(body, *models, tran=".tran 0 10u 0 1u"):
    return simulate(f"t\n{body}\n{library().models_for(list(models))}\n{tran}\n.end")


def at(result, name, time):
    signal = result[name]
    return float(np.interp(time, signal.t, signal.y))


@pytest.mark.parametrize("name", ["IRFP460", "IRF830", "AO3402", "DMP2035U", "CSD18534KCS",
                                  "AON7401", "FDV303N", "IRF9510", "AOT290L"])
def test_mosfets_have_their_on_resistance(name):
    part = library().parts[name]
    sign = 1 if part.kind[0] == "N" else -1
    gate = float(part.info.split(" at ")[1].split(" V")[0])
    amps = part.specs["ID"] * 0.2
    source = f"I1 0 d {amps}" if sign > 0 else f"I1 d 0 {amps}"
    result = run(f"Vg g 0 {sign * gate}\n{source}\nM1 d g 0 0 {name}", name)
    assert abs(at(result, "V(d)", 1e-5)) / amps == pytest.approx(part.specs["RDSon"], rel=0.15)


@pytest.mark.parametrize("name", ["FMMT617", "ZTX751", "2SC5200", "2SA1943", "SS9014", "KSA1381"])
def test_transistors_have_their_gain(name):
    part = library().parts[name]
    sign = 1 if part.kind.startswith("NPN") else -1
    amps = part.specs["IC"] * 0.05
    base = amps / part.specs["hFE"]
    source = f"Ib 0 b {base}" if sign > 0 else f"Ib b 0 {base}"
    result = run(f"Vc c 0 {5 * sign}\n{source}\nQ1 c b 0 {name}", name)
    assert abs(at(result, "I(Vc)", 1e-5)) / amps == pytest.approx(1, rel=0.3)


@pytest.mark.parametrize("name", ["1N4150", "6A10", "FR207", "ES1J", "BAT85", "SS54", "MBR10100",
                                  "1N5711", "BYV29-500"])
def test_diodes_have_their_forward_voltage(name):
    part = library().parts[name]
    result = run(f"I1 0 a {part.specs['IF']}\nD1 a 0 {name}", name)
    assert at(result, "V(a)", 1e-5) == pytest.approx(part.specs["VF"], abs=0.05)


@pytest.mark.parametrize("name, vin, volts", [("MCP1700_3V3", 5, 3.3), ("HT73_5V", 9, 5),
                                              ("XC6206_3V3", 5, 3.3), ("LD1117_3V3", 5, 3.3),
                                              ("LM78M_12V", 15, 12), ("AP2112_1V8", 5, 1.8)])
def test_regulators(name, vin, volts):
    load = volts / 0.05
    result = run(f"V1 in 0 PWL(0 0 50u {vin})\nX1 in 0 out {name}\nCo out 0 10u\nR1 out 0 {load}",
                 name, tran=".tran 0 5m 0")
    assert at(result, "V(out)", 5e-3) == pytest.approx(volts, rel=0.02)


@pytest.mark.parametrize("name, levels", [("MAX809S", (0, 0, 1)), ("MAX803S", (0, 0, 1)),
                                          ("MAX810S", (1, 1, 0)), ("MCP100_300", (0, 0, 1))])
def test_reset_chips_wait_until_the_supply_is_there(name, levels):
    result = run(f"V1 v 0 PWL(0 0 1m 2.8 5m 2.8 5.1m 3.3)\nX1 0 q v {name} Tdel=5m\nR1 v q 10k",
                 name, tran=".tran 0 20m 0")
    assert tuple(int(at(result, "V(q)", t) > 1.4) for t in (4e-3, 8e-3, 15e-3)) == levels


@pytest.mark.parametrize("name", ["MCP6001", "TS922", "LF353", "NJM4580", "LM4562", "CA3140"])
def test_opamps_follow_their_input(name):
    volts = min(library().parts[name].specs["Vmax"], 12)
    result = run(f"V1 vcc 0 {volts}\nV2 in 0 PULSE({volts * .4} {volts * .6} 10u 1u 1u 1m 2m)\n"
                 f"X1 in out vcc 0 out {name}\nR1 out 0 10k", name, tran=".tran 0 200u 0")
    assert at(result, "V(out)", 9e-6) == pytest.approx(volts * 0.4, abs=0.02)
    assert at(result, "V(out)", 190e-6) == pytest.approx(volts * 0.6, abs=0.02)


@pytest.mark.parametrize("name", ["MCP6541", "MCP6561", "MAX941", "TS3021", "TLV3201", "TLV3601",
                                  "TLV7011"])
@pytest.mark.parametrize("load", ["vcc o 10k", "o 0 1Meg", "o 0 1k"])
def test_comparators_survive_their_own_edges(name, load):
    """Without the capacitance of the pin these runs stopped with "Timestep too small"."""
    result = run(f"V1 vcc 0 5\nV2 a 0 PULSE(1.5 2.5 20u 100n 100n 60u 120u)\nVr b 0 2\n"
                 f"X1 a b vcc 0 o {name}\nR1 {load}", name, tran=".tran 0 240u 0")
    assert at(result, "V(o)", 19e-6) < 0.5
    assert at(result, "V(o)", 79e-6) > 4


@pytest.mark.parametrize("name", ["LM393", "LM339", "LMV331", "LMV393", "TLC372", "TLV1701"])
@pytest.mark.parametrize("edge", ["1n", "100n", "5u"])
def test_open_collector_comparators_survive_their_own_edges(name, edge):
    result = run(f"V1 vcc 0 5\nV2 a 0 PULSE(1.5 2.5 20u {edge} {edge} 60u 120u)\nVr b 0 2\n"
                 f"X1 a b vcc 0 o {name}\nR1 vcc o 10k", name, tran=".tran 0 240u 0")
    assert at(result, "V(o)", 19e-6) < 0.5
    assert at(result, "V(o)", 79e-6) > 4


def test_charge_pump():
    result = run("V1 i 0 5\nX1 i 0 o MAX660\nC1 o 0 10u\nR1 o 0 100", "MAX660", tran=".tran 0 5m 0")
    assert at(result, "V(o)", 5e-3) == pytest.approx(-5 * 100 / 106.5, rel=0.02)
