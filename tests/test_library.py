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
