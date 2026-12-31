"""Inductors for radio frequencies: inductance, resonance, losses and resistance of every one."""

import math

import numpy as np
import pytest

from simplespice.library import library
from simplespice.simulate import simulate

PARTS = [p for p in library().parts.values() if p.kind == "RF inductor" and p.specs]


def impedance(models, commands, params=""):
    lines = [f"I{i} 0 n{i} AC 1\nX{i} n{i} 0 {m} {params}" for i, m in enumerate(models)]
    result = simulate("t\n" + "\n".join(lines) + "\n" + library().models_for(set(models))
                      + f"\n{commands}\n.end")
    found = {s.name.lower(): s for s in result.signals}
    return [found[f"v(n{i})"] for i in range(len(models))]


def test_how_many():
    assert len(PARTS) == 826


@pytest.mark.parametrize("parts", [pytest.param(PARTS[i:i + 60], id=str(i))
                                   for i in range(0, len(PARTS), 60)])
def test_inductors(logic_sim, parts):
    names = [p.value for p in parts]
    direct = impedance(names, ".ac lin 1 1 1")
    for part, dc, s in zip(parts, direct, impedance(names, ".ac dec 200 1Meg 30G")):
        inductance, resonance, q, rdc = (part.specs[k] for k in ("Lnom", "Fres", "Qmax", "Rdc"))
        assert dc.y[0].real == pytest.approx(rdc, rel=0.01), part.id
        assert dc.y[0].imag / (2 * math.pi * inductance) == pytest.approx(1, abs=0.42), part.id
        z = np.interp(resonance / 10, s.t, s.y.imag)
        assert z / (0.2 * math.pi * resonance * inductance) == pytest.approx(1, abs=0.17), part.id
        assert s.t[np.argmax(s.y.imag < 0)] == pytest.approx(resonance, rel=0.06), part.id
        assert (s.y.imag / s.y.real).max() == pytest.approx(q, rel=0.3), part.id


@pytest.mark.parametrize("ind, rdc, q, fq, fres", [
    (100e-9, 0.15, 50, 200e6, 1.5e9), (3.3e-9, 0.05, 70, 2.4e9, 9e9), (10e-6, 2, 30, 7.9e6, 60e6)])
def test_your_own_values(logic_sim, ind, rdc, q, fq, fres):
    params = f"L={ind} Rdc={rdc} Q={q} Fq={fq} Fres={fres}"
    low, = impedance(["RFIND"], ".ac lin 1 1k 1k", params)
    assert low.y[0].real == pytest.approx(rdc, rel=0.01)
    assert low.y[0].imag / (2e3 * math.pi) == pytest.approx(ind, rel=0.1)
    at, = impedance(["RFIND"], f".ac lin 1 {fq} {fq}", params)
    assert at.y[0].imag / at.y[0].real == pytest.approx(q, rel=0.12)
    s, = impedance(["RFIND"], ".ac dec 500 1Meg 30G", params)
    assert s.t[np.argmax(s.y.imag < 0)] == pytest.approx(fres, rel=0.03)


def test_matching_network(logic_sim):
    """200 ohm to 50 ohm at 434 MHz with real parts: the match is good, and some power is lost."""
    models = library().models_for({"WE_744761133A", "WE_885012005052"})
    result = simulate("t\nV1 g 0 AC 1\nR1 g a 50\nXL a b WE_744761133A\nXC b 0 WE_885012005052\n"
                      f"R2 b 0 200\n{models}\n.ac lin 201 300Meg 600Meg\n.end")
    out = next(s for s in result.signals if s.name.lower() == "v(b)")
    gain = np.abs(out.y) ** 2 / 200 / (1 / 4 / 50)      # share of the available power
    assert 0.8 < gain.max() < 0.99 and 380e6 < out.t[np.argmax(gain)] < 480e6
