"""Power loss, temperature of the air, and parts that warm up."""

import numpy as np
import pytest

from simplespice.heat import mean, powers
from simplespice.library import library
from simplespice.simulate import simulate


def run(circuit, *models):
    return simulate(f"t\n{circuit}\n{library().models_for(models)}\n.end")


def last(result, name):
    return float(result[name].y[-1])


def names(result):
    return [s.name for s in result.signals]


CIRCUITS = {
    "bipolar": ("V1 c 0 12\nI1 0 b 100u\nR1 c x 100\nQ1 x b 0 0 BC547\nQ2 0 e c 0 BC557\nR2 e 0 1Meg",
                ["BC547", "BC557"]),
    "mosfets": ("V1 d 0 -12\nVg g 0 -5\nR1 d x 3\nM1 x g 0 0 AO3401A\nV2 e 0 9\nR2 e y 3\n"
                "M2 y e 0 0 AO3400A", ["AO3401A", "AO3400A"]),
    "darlington": ("V1 c 0 12\nI1 0 b 1m\nR1 c x 10\nXQ1 x b 0 TIP122", ["TIP122"]),
    "regulator": ("V1 i 0 12\nX1 i 0 o LM7805\nC1 o 0 1u\nR1 o 0 10\nX2 i 0 p LM2940_5\nR2 p 0 10",
                  ["LM7805", "LM2940_5"]),
    "amplifier": ("V1 p 0 12\nX1 a o p 0 o LM358\nR1 p a 10k\nR2 a 0 10k\nR3 o 0 2k", ["LM358"]),
    "reference": ("V1 i 0 12\nR1 i k 1k\nR2 k r 10k\nR3 r 0 10k\nX1 k 0 r TL431", ["TL431"]),
}


@pytest.mark.parametrize("name", CIRCUITS)
def test_no_energy_gets_lost(logic_sim, name):
    circuit, models = CIRCUITS[name]
    result = run(circuit + "\n.tran 0 1m", *models)
    watts = {s.name: last(result, s.name) for s in powers(result)}
    supplied = -sum(w for n, w in watts.items() if n[2] in "VI")
    assert supplied > 1e-3 and sum(watts.values()) == pytest.approx(0, abs=1e-3 * supplied)
    assert all(w >= -1e-9 for n, w in watts.items() if n[2] not in "VI")
    parts = {line.split()[0].replace("XQ", "Q") for line in circuit.splitlines()}
    assert {n[2:-1] for n in watts} == parts - {"C1"}


def test_loss_of_a_coil(logic_sim):
    result = run("I1 0 a SIN(0 2 1k)\nL1 a 0 1m Rser=0.5\n.tran 0 2m 1m 1u")
    loss = result["P(L1)"]
    assert loss.unit == "W" and mean(loss.t, loss.y) == pytest.approx(1.0, rel=0.01)    # 2 A rms²
    assert "P(L1)" not in names(run("I1 0 a SIN(0 2 1k)\nL1 a 0 1m\n.tran 1m"))


def test_temperatures(logic_sim):
    result = run("I1 0 a 1m\nD1 a 0 1N4148\n.temp -40 25 85\n.tran 1u", "1N4148")
    volts = [last(result, f"V(a) {t}°C") for t in (-40, 25, 85)]
    assert np.diff(volts) == pytest.approx([-0.13, -0.12], rel=0.25)        # -2 mV/K
    assert result.runs == {"-40°C": -40, "25°C": 25, "85°C": 85}
    signal = result["V(a) 85°C"]
    assert (signal.base, signal.run) == ("V(a)", "85°C")


@pytest.mark.parametrize("text, count", [(".step temp 0 100 25", 5), (".step temp list -20 60", 2),
                                         (".temp 50", 1), (".options temp=50", 1)])
def test_ways_to_set_the_temperature(logic_sim, text, count):
    result = run(f"I1 0 a 1m\nD1 a 0 1N4148\n{text}\n.tran 1u", "1N4148")
    assert sum(s.base == "V(a)" for s in result.signals) == count


ON = "V1 d 0 30\nVg g 0 10\nR1 d x 3\nM1 x g 0 0 IRF540N\n.tran 0 1m\n"


def test_resistance_of_a_warm_mosfet(logic_sim):
    result = run(ON + ".temp 25 125", "IRF540N")
    assert last(result, "V(x) 125°C") / last(result, "V(x) 25°C") == pytest.approx(1.9, rel=0.05)


def test_part_warms_up(logic_sim):
    cold = run(ON, "IRF540N")
    warm = run(ON + "*@heating\n*@heatsink M1 10", "IRF540N")
    rise = warm.rises["", "M1"]
    assert not warm.warnings and last(warm, "P(M1)") > 1.15 * last(cold, "P(M1)")
    assert rise == pytest.approx(last(warm, "P(M1)") * 11.15, abs=1)        # 1.15 K/W to the case


def test_without_a_heat_sink_it_gets_too_hot(logic_sim):
    result = run(ON, "IRF540N")
    assert len(result.warnings) == 1 and "M1 (IRF540N) would reach" in result.warnings[0]
    warnings = run(ON + "*@heating", "IRF540N").warnings
    assert any("runaway" in w for w in warnings)


@pytest.mark.parametrize("name, millivolts", [("BZX84C3V3", -2.4), ("BZX84C5V1", -0.8),
                                              ("BZX84C12", 8.4), ("1N4742A", 8.4)])
def test_drift_of_zener_diodes(logic_sim, name, millivolts):
    amps = 21e-3 if name.startswith("1N") else 5e-3
    result = run(f"I1 0 k {amps}\nD1 0 k {name}\n.temp 25 75\n.tran 1u", name)
    drift = (last(result, "V(k) 75°C") - last(result, "V(k) 25°C")) / 50
    assert drift * 1e3 == pytest.approx(millivolts, abs=0.35)


def test_every_part_has_thermal_data():
    passive = ("Cable", "RF transformer", "RF mixer", "RF filter",
               "Insulated DC/DC module", "Mains module")
    for part in library().parts.values():
        if part.kind not in passive and part.category not in (
                "Everyday parts", "Tubes", "Crystals and oscillators", "Motors and loads",
                "Real capacitors", "Real inductors", "Transformers and chokes"):
            assert bool(part.kind) <= bool(part.thermal), part.id
        if part.thermal:
            air, case, limit = map(float, part.thermal.split())
            # transistors of gallium nitride may reach 225 degrees
            nitride = part.id.startswith("CGH400")
            highest = 275 if part.category == "Real resistors" else 225 if nitride else 200
            assert air > case > 0 and 80 <= limit <= highest, part.id


def test_ac_analysis_has_no_power(logic_sim):
    result = run("V1 a 0 AC 1\nR1 a b 1k\nC1 b 0 1u\n.ac dec 5 1 1k\n.temp 0 50")
    assert not powers(result) and "V(b) 50°C" in names(result)


DIVIDER = "V1 a 0 5\nR2 a b 10k\nXR1 b 0 NTC_10k\nD1 a d 1N4148\nR3 d 0 1k\n.tran 1m\n"


def test_one_part_at_several_temperatures(logic_sim):
    result = run(DIVIDER + "*@temperature R1 0 to 100 step 50", "NTC_10k", "1N4148")
    volts = [last(result, f"V(b) {t}°C") for t in (0, 50, 100)]
    assert volts[0] > 3.5 and 1.2 < volts[1] < 1.6 and volts[2] < 0.4
    diode = [last(result, f"V(d) {t}°C") for t in (0, 50, 100)]
    assert max(diode) - min(diode) < 1e-9                   # that one stays at 27 °C
    assert result.air("50°C") == 27 and result.air("50°C", "R1") == 50 and not result.warnings


def test_own_temperature_of_a_diode(logic_sim):
    normal = run(DIVIDER, "NTC_10k", "1N4148")
    hot = run(DIVIDER + "*@temperature D1 100", "NTC_10k", "1N4148")
    assert last(hot, "V(d)") - last(normal, "V(d)") == pytest.approx(0.14, abs=0.03)
    assert last(hot, "V(b)") == pytest.approx(last(normal, "V(b)"))


def test_problems_with_own_temperatures(logic_sim):
    models = "NTC_10k", "1N4148"
    assert "no such part" in run(DIVIDER + "*@temperature R9 50", *models).warnings[0]
    assert "does not depend" in run(DIVIDER + "*@temperature R2 50", *models).warnings[0]
    for text in ("*@temperature R1 0 50\n*@temperature D1 0 50", "*@temperature R1 0 50\n.temp 0 9"):
        with pytest.raises(ValueError, match="Only one thing"):
            run(DIVIDER + text, *models)
    with pytest.raises(ValueError, match="temperature of R1"):
        run(DIVIDER + "*@temperature R1 warm", *models)


def test_parts_inside_of_others_stay_cool(logic_sim):
    """D1 of the drawing is not the D1 inside of the optocoupler."""
    text = ("V1 a 0 5\nR1 a b 330\nX1 b 0 a c PC817B\nR2 c 0 1k\nD1 a d 1N4148\nR3 d 0 1k\n.tran 1m\n")
    cold, hot = (run(text + more, "PC817B", "1N4148") for more in ("", "*@temperature D1 120"))
    assert last(hot, "V(b)") == pytest.approx(last(cold, "V(b)"), abs=1e-9)
