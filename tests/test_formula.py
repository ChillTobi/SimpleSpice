"""Math with signals."""

import numpy as np
import pytest

from simplespice.formula import Formula, FormulaError, add_all, evaluate
from simplespice.simulate import Result, Signal, simulate

T = np.linspace(0, 1e-2, 2001)
W = 2 * np.pi * 1000


@pytest.fixture
def result():
    return Result([Signal("V(in)", "voltage", T, 10 * np.sin(W * T)),
                   Signal("V(out)", "voltage", T, 5 * np.sin(W * T) + 1),
                   Signal("I(R1)", "current", T, 2 * np.sin(W * T)),
                   Signal("P(R1)", "power", T, 20 * np.sin(W * T) ** 2),
                   Signal("V(net-1+)", "voltage", T, 0 * T + 3),
                   Signal("clk", "logic", np.array([0, 2e-3, 5e-3]), np.array([0.0, 1, 0]))],
                  tstop=1e-2)


def calc(result, text):
    signal, = evaluate(Formula("m", text), result)
    return signal


@pytest.mark.parametrize("text, value, unit", [
    ("V(in)-V(out)", lambda s: 5 * s - 1, "V"),
    ("v(IN,out)", lambda s: 5 * s - 1, "V"),
    ("V(in, 0)", lambda s: 10 * s, "V"),
    ("V(in)*I(R1)", lambda s: 20 * s * s, "W"),
    ("-V(in)^2/4k", lambda s: -100 * s * s / 4000, "V·V"),
    ("(V(out)-1)/5+2*3", lambda s: s + 6, "V"),
    ("2+3*4^2", lambda s: 50 + 0 * s, ""),
    ("2^-1", lambda s: 0.5 + 0 * s, ""),
    ("V(out)+2.5V", lambda s: 5 * s + 3.5, "V"),
    ("max(V(in), 0)", lambda s: np.maximum(10 * s, 0), "V"),
    ("min(V(in), 2, 1)", lambda s: np.minimum(10 * s, 1), "V"),
    ("abs(I(R1))", lambda s: 2 * abs(s), "A"),
    ("sqrt(P(R1)*5)", lambda s: 10 * abs(s), ""),
    ("V(in)>5", lambda s: 1.0 * (10 * s > 5), ""),
    ("V(net-1+)*1Meg", lambda s: 3e6 + 0 * s, "V"),
    ('"V(net-1+)"', lambda s: 3 + 0 * s, "V"),
    ("db(V(out)/V(out)*10)", lambda s: 20 + 0 * s, "dB"),
    ("time*1k", lambda s: T * 1e3, "s"),
    ("sin(2*pi*1k*time)", lambda s: s, ""),
])
def test_values_and_units(result, text, value, unit):
    signal = calc(result, text)
    assert signal.unit == unit
    assert signal.y == pytest.approx(value(np.sin(W * T)), abs=1e-6, rel=1e-6)


def test_over_time(result):
    assert calc(result, "avg(V(out))").y[0] == pytest.approx(1, abs=1e-6)
    assert calc(result, "rms(V(in))").y[-1] == pytest.approx(10 / 2 ** 0.5, rel=1e-4)
    slope = calc(result, "d(V(in))")
    assert slope.unit == "V/s" and slope.y.max() == pytest.approx(10 * W, rel=1e-3)
    energy = calc(result, "int(P(R1))")
    assert energy.unit == "J" and energy.y[-1] == pytest.approx(0.1, rel=1e-4)
    moving = calc(result, "mean(V(out), 1m)").y
    assert moving[T > 1.01e-3] == pytest.approx(1, abs=1e-3) and moving[0] == pytest.approx(1)


def test_logic_signals_are_0_and_1(result):
    signal = calc(result, "clk*V(net-1+)")
    assert signal.y[signal.t == 2e-3] == 3 and signal.y[signal.t < 2e-3].max() == 0
    assert signal.y[signal.t >= 5e-3].max() == 0
    assert calc(result, "avg(clk)").y[0] == pytest.approx(0.3, rel=1e-6)


@pytest.mark.parametrize("text, problem", [
    ("", "empty"), ("V(in)+", "ends too early"), ("V(nix)", "no signal V(nix)"),
    ("(V(in)", 'a ")" missing'), ("V(in) V(out)", "not expected"), ("foo(1)", "no function foo"),
    ("rms()", "not expected"), ("mean(V(in))", "needs 2 values"), ("V(in)$2", "does not belong"),
    ("ln(0-1)", "nowhere a number"), ("__import__('os')", "does not belong"),
    ("(" * 200 + "1" + ")" * 200, "too many brackets"), ("1+" * 400 + "1", "too long"),
    ("9^9^9^9^9", "nowhere a number"), ("os.system", "no signal"),
])
def test_errors(result, text, problem):
    with pytest.raises(FormulaError, match=problem.replace("(", r"\(").replace(")", r"\)")):
        calc(result, text)


def test_formulas_use_each_other(result):
    problems = add_all([Formula("diff", "V(in)-V(out)"), Formula("half", "diff/2"),
                        Formula("bad", "later*2"), Formula("diff", "1")], result)
    assert result["half"].y == pytest.approx(result["diff"].y / 2) and result["half"].unit == "V"
    assert [p.split(":")[0] for p in problems] == ["bad", "diff"]
    add_all([], result)
    assert not [s for s in result.signals if s.kind == "math"]


def test_every_temperature(logic_sim):
    result = simulate("t\nV1 a 0 1\nR1 a b 1k tc=10m\nR2 b 0 1k\n.temp 27 127\n.tran 1m\n.end")
    assert not add_all([Formula("r", "V(a,b)/I(R1)")], result)
    assert result["r 27°C"].y[-1] == pytest.approx(1000) and result["r 27°C"].unit == "Ω"
    assert result["r 127°C"].y[-1] == pytest.approx(2000, rel=1e-3)
    assert result["r 127°C"].run == "127°C"


def test_ac(logic_sim):
    result = simulate("t\nV1 a 0 AC 1\nR1 a b 1k\nC1 b 0 1u\n.ac dec 20 10 10k\n.end")
    impedance = calc(result, "V(b)/I(C1)")
    assert impedance.unit == "Ω" and np.iscomplexobj(impedance.y)
    assert impedance.y == pytest.approx(1 / (2j * np.pi * impedance.t * 1e-6))
    assert calc(result, "d(V(b))*1u").y == pytest.approx(result["I(C1)"].y)
    gain = calc(result, "db(V(b)/V(a))")
    assert gain.unit == "dB" and not np.iscomplexobj(gain.y)
    assert gain.y[-1] == pytest.approx(-36, abs=0.1)
    assert calc(result, "ph(V(b))").y[-1] == pytest.approx(-89, abs=0.2)
    with pytest.raises(FormulaError, match="no sense"):
        calc(result, "rms(V(b))")
