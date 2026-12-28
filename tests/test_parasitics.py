"""Resistance, inductance and capacitance that belong to a part."""

import pytest

from simplespice.logic import NetlistError, translate
from simplespice.simulate import simulate


def run(circuit):
    result = simulate(f"test\n{circuit}\n.end")
    return {s.name: s for s in result.signals}


def last(signals, name):
    return float(signals[name].y[-1])


def test_series_resistance_of_a_capacitor(logic_sim):
    s = run("I1 0 a PULSE(0 1 1u 1n 1n 1 2)\nC1 a 0 100u Rser=50m\n.tran 0 3u 0 10n")
    t, y = s["V(a)"].t, s["V(a)"].y
    assert y[t > 1.01e-6][0] == pytest.approx(50e-3, rel=0.01)          # the step
    assert y[-1] == pytest.approx(50e-3 + 2e-6 / 100e-6, rel=0.01)      # and the charge
    assert last(s, "I(C1)") == pytest.approx(1, rel=1e-3)
    assert not any("ssx" in name.lower() for name in s)


def test_leakage_counts_as_current_of_the_capacitor(logic_sim):
    s = run("V1 a 0 10\nC1 a 0 1u Rpar=1Meg Rser=1\n.tran 1m")
    assert last(s, "I(C1)") == pytest.approx(10e-6, rel=1e-3)
    assert [n for n in s if "C1" in n] == ["I(C1)", "P(C1)"]
    assert last(s, "P(C1)") == pytest.approx(100e-6, rel=1e-3)


def test_series_inductance_of_a_capacitor(logic_sim):
    s = run("I1 0 a PULSE(0 1 100n 100n 100n 1 2)\nR1 a 0 1k\nC1 a 0 1 Lser=10n\n.tran 0 200n 0 1n")
    t, y = s["V(a)"].t, s["V(a)"].y
    assert y[(t > 140e-9) & (t < 180e-9)].mean() == pytest.approx(0.1, rel=0.02)    # L di/dt


def test_coil(logic_sim):
    s = run("V1 a 0 1\nL1 a 0 10u Rser=0.5 Cpar=10p Rpar=10k\n.tran 200u")
    assert last(s, "I(L1)") == pytest.approx(2, rel=1e-3)


def test_coupled_coils_keep_working(logic_sim):
    s = run("V1 a 0 SINE(0 1 100k)\nL1 a 0 100u Rser=1m\nL2 b 0 400u Rser=1m\nK1 L1 L2 1\n"
            "R1 b 0 1k\n.tran 0 20u 0 50n")
    assert s["V(b)"].y.max() == pytest.approx(2, rel=0.02)


def test_source(logic_sim):
    s = run("V1 a 0 10 Rser=2\nR1 a 0 3\n.tran 1u")
    assert last(s, "V(a)") == pytest.approx(6) and last(s, "I(V1)") == pytest.approx(-2)


def test_information_for_people_is_left_out():
    text = translate('t\nC1 a 0 10u V=25 Irms=1 Rser=5m mfg="Some Maker" pn="A B" type="X5R"\n'
                     '.end').netlist
    assert "Maker" not in text and "Irms" not in text and "V=25" not in text and "5m" in text


def test_nothing_changes_without_them():
    assert "C1 a 0 10u IC=2" in translate("t\nC1 a 0 10u IC=2 Rser=0\n.end").netlist


def test_below_zero_is_an_error():
    with pytest.raises(NetlistError, match="Rser is below zero"):
        translate("t\nC1 a 0 10u Rser=-1\n.end")
