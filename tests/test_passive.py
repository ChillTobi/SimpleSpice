"""Real capacitors, inductors that saturate, ferrite beads, mains transformers and cables."""
import re

import numpy as np
import pytest
from test_components import of
from test_library import last, run

from simplespice.library import library


def low(c, esr):
    """A frequency where neither the ESR nor the inductance matters."""
    return min(1e-3 / (2 * np.pi * c * esr), 1 / (2 * np.pi * np.sqrt(c * 30e-9)) / 30)


@of("Electrolytic capacitor", "Film capacitor", "Ceramic capacitor")
def test_capacitor(logic_sim, part):
    """C at a low frequency, and the ESR at the frequency where C and ESL cancel."""
    c, esr = part.specs["Cnom"], part.specs["ESR"]
    f = low(c, esr)
    s = run(f"I1 0 a AC 1\nR1 a 0 1T\nX1 a 0 {part.value}\n.ac lin 1 {f} {f}", part.value)
    z = s["v(a)"].y[0]
    assert -z.imag * 2 * np.pi * f * c == pytest.approx(1, rel=0.02)
    s = run(f"I1 0 a AC 1\nX1 a 0 {part.value}\n.ac dec 200 10 10G", part.value)
    f = s["v(a)"].t[np.argmin(abs(s["v(a)"].y))]
    s = run(f"I1 0 a AC 1\nX1 a 0 {part.value}\n.ac lin 501 {0.98 * f} {1.02 * f}", part.value)
    assert min(abs(s["v(a)"].y)) == pytest.approx(esr, rel=0.05)


@of("Ceramic capacitor")
def test_ceramic_capacitor_loses_capacitance(logic_sim, part):
    volts, c = part.specs["Vrat"] / 2, part.specs["Cnom"]
    f = low(c, part.specs["ESR"])
    s = run(f"V1 a 0 {volts} AC 1\nX1 a 0 {part.value}\n.ac lin 1 {f} {f}", part.value)
    left = abs(s["i(v1)"].y[0].imag) / (2 * np.pi * f * c)
    stated = re.search(r"about (\d+) %", part.info)
    assert left == pytest.approx(int(stated[1]) / 100 if stated else 1, abs=0.02)


def test_ceramic_capacitor_takes_its_charge(logic_sim):
    """Charged with 1 mA: the voltage rises faster and faster, by the charge C V50 atan(V / V50)."""
    s = run("I1 0 a PWL(0 0 1u 1m)\nR1 a 0 1G\nX1 a 0 MLCC C=1u V50=10 ESR=1m\n"
            ".tran 0 12m 0 10u uic", "MLCC")
    y = s["v(a)"]
    for t in (4e-3, 8e-3, 11e-3):
        assert np.interp(t, y.t, y.y) == pytest.approx(10 * np.tan(t * 1e-3 / 1e-5), rel=0.02)


@of("Power inductor")
def test_power_inductor(logic_sim, part):
    """Rdc, L with a small current, and as much less at Isat as the part says."""
    ind, isat, rdc = (part.specs[k] for k in ("Lnom", "Isat", "Rdc"))
    own = re.search(r"Fres=(\S+?)Meg", library().models_for([part.value]))
    f = 100 * rdc / ind / (2 * np.pi)
    if own:                                 # well below the resonance, which would raise the reading
        f = min(f, float(own[1]) * 1e6 / 10)
    lost = re.search(r"lost (\d+) %", part.info)
    for amps, factor in ((0, 1), (isat, 1 - int(lost[1]) / 100)):
        s = run(f"I1 0 a {amps} AC 1\nX1 a 0 {part.value}\n.ac lin 1 {f} {f}", part.value)
        assert s["v(a)"].y[0].imag / (2 * np.pi * f * ind) == pytest.approx(factor, rel=0.03)
    s = run(f"I1 0 a {isat}\nX1 a 0 {part.value}\n.tran 1u", part.value)
    assert last(s, "v(a)") == pytest.approx(isat * rdc, rel=0.01)


def test_saturation_makes_the_current_rise_faster(logic_sim):
    s = run("V1 a 0 PULSE(0 10 1u 1n 1n 1)\nX1 a 0 POWERIND L=10u Isat=5 Rdc=1m\n"
            ".tran 0 12u 0 10n", "POWERIND")
    i = s["i(v1)"]
    early, late = (-np.interp([a, a + 1e-6], i.t, i.y) for a in (2e-6, 9e-6))
    assert early[1] - early[0] == pytest.approx(1, rel=0.03)
    assert late[1] - late[0] > 1.8


@pytest.mark.parametrize("ind, cap", [("IND_33u_12", "ECL_470u_25V"), ("IND_10u_6", "X5R_22u_10V_0805"),
                                      ("IND_100u_T27", "EC_1000u_25V"),
                                      ("IHLP6767GZ01_10u", "MSASG32MSB5226MPNA01"),
                                      ("LSXNH8080YKL100MJG", "RVI136_470u_25V")])
def test_in_a_step_down_converter(logic_sim, ind, cap):
    """Several duty cycles, as an unlucky model stops only at some of them."""
    for on in (1.7, 1.88, 2.06, 2.24):
        s = run(f"V1 in 0 PWL(0 0 1m 12)\nV2 g 0 PULSE(0 5 0 20n 20n {on}u 5u)\nS1 in sw g 0 SW\n"
                "D1 0 sw SS54\n.model SW SW(Ron=20m Roff=1Meg Vt=2.5 Vh=-2)\n"
                f"X1 sw out {ind}\nX2 out 0 {cap}\nR1 out 0 1\n.tran 0 6m 5m 50n", ind, cap, "SS54")
        y = s["v(out)"]
        assert np.trapezoid(y.y, y.t) / np.ptp(y.t) == pytest.approx(12 * on / 5 - 0.4, abs=0.4)


@of("Ferrite bead")
def test_ferrite_beads(logic_sim, part):
    s = run(f"I1 0 a 0 AC 1\nX1 a 0 {part.value}\n.ac lin 1 100Meg 100Meg", part.value)
    assert abs(s["v(a)"].y[0]) == pytest.approx(part.specs["Z100"], rel=0.06)


@of("Mains transformer")
def test_mains_transformer(logic_sim, part):
    """The rated voltage at the rated load."""
    volts, va = part.specs["Vsec"], part.specs["VA"]
    s = run(f"V1 a 0 SINE(0 {230 * 2 ** 0.5} 50)\nX1 a 0 b 0 {part.value}\nR1 b 0 {volts ** 2 / va}\n"
            ".tran 0 0.3 0.26 50u", part.value)
    y = s["v(b)"]
    assert np.sqrt(np.trapezoid(y.y ** 2, y.t) / np.ptp(y.t)) == pytest.approx(volts, rel=0.05)


CABLES = [p for p in library().parts.values() if p.category == "Transmission lines" and " Ω. " in p.info]


@pytest.mark.parametrize("part", CABLES, ids=lambda p: p.id)
def test_cables(logic_sim, part):
    z, loss = (float(re.search(rx, part.info)[1])
               for rx in (r"([\d.]+) Ω\.", r"([\d.]+) dB in 100 m"))
    s = run(f"V1 a 0 AC 2\nR1 a b {z}\nX1 b 0 c 0 {part.value} Len=10\nR2 c 0 {z}\n"
            ".ac lin 1 100Meg 100Meg", part.value)
    assert -20 * np.log10(abs(s["v(c)"].y[0])) == pytest.approx(loss / 10, rel=0.05, abs=0.02)
