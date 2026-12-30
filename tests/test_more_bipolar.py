"""The families of bipolar transistors: voltage and gain groups, complements, switching speed."""

import pytest
from test_library import last, run

from simplespice.library import library

PARTS = library().parts


@pytest.mark.parametrize("names, volts", [
    ("TIP31 TIP31A TIP31B TIP31C", (40, 60, 80, 100)),
    ("BD240 BD240A BD240B BD240C", (45, 60, 80, 100)),
    ("BD433 BD435 BD437 BD439 BD441", (22, 32, 45, 60, 80)), ("BD234 BD236 BD238", (45, 60, 80)),
    ("BCP54 BCP55 BCP56", (45, 60, 80)), ("TIP110 TIP111 TIP112", (60, 80, 100)),
    ("BDV64 BDV64A BDV64B BDV64C", (60, 80, 100, 120)),
    ("BDX54 BDX54A BDX54B BDX54C", (45, 60, 80, 100)),
])
def test_voltage_groups(names, volts):
    parts = [PARTS[name] for name in names.split()]
    assert tuple(part.specs["VCEO"] for part in parts) == volts
    assert len({(part.kind, part.package, part.specs["IC"], part.specs["hFE"]) for part in parts}) == 1


def gain(name, amps, base):
    sign = 1 if PARTS[name].kind.startswith("NPN") else -1
    s = run(f"I1 0 b {sign * base}\nV1 c 0 {sign * 5}\nQ1 c b 0 {name}\n.tran 1u 1m", name)
    return sign * last(s, "ic(q1)") / base


@pytest.mark.parametrize("name", ["BC546", "BC547", "BC557", "BC847", "BC857", "BC550", "BC860"])
def test_gain_groups(logic_sim, name):
    """A, B and C at 2 mA: 110 to 220, 200 to 450 and 420 to 800"""
    limits = {"A": (110, 220), "B": (200, 450), "C": (420, 800)}
    found = [group for group in limits if name + group in PARTS]
    assert len(found) >= 2
    for group in found:
        low, high = limits[group]
        assert low < gain(name + group, 2e-3, 2e-3 / (low * high) ** 0.5) < high


@pytest.mark.parametrize("name", ["BC337", "BC327", "BC817", "BC807"])
def test_medium_power_gain_groups(logic_sim, name):
    """-16, -25 and -40 at 100 mA: 100 to 250, 160 to 400 and 250 to 600 (630)"""
    for group, low, high in ((16, 100, 250), (25, 160, 400), (40, 250, 630)):
        assert low < gain(f"{name}-{group}", 0.1, 0.1 / (low * high) ** 0.5) < high


@pytest.mark.parametrize("npn, pnp", [
    ("MJ15003", "MJ15004"), ("MJ802", "MJ4502"), ("BD243C", "BD244C"), ("2N3773", "2N6609"),
    ("2SD882", "2SB772"), ("MPSA06", "MPSA56"), ("KSC1845", "KSA992"), ("MJE15034", "MJE15035"),
    ("BDX53C", "BDX54C"), ("TIP142", "TIP147"), ("2N6284", "2N6287"), ("BD679", "BD680"),
])
def test_complements(npn, pnp):
    a, b = PARTS[npn], PARTS[pnp]
    assert a.kind == b.kind.replace("PNP", "NPN") and b.kind.startswith("PNP")
    assert a.specs["VCEO"] == b.specs["VCEO"]
    assert b.specs["hFE"] == pytest.approx(a.specs["hFE"], rel=0.4)


def test_darlington_diode(logic_sim):
    """The diode inside takes the current of a coil, in both polarities."""
    for name, sign in (("TIP112", 1), ("BDX54C", -1), ("MJ11016", 1), ("2N6287", -1)):
        s = run(f"I1 {'c 0' if sign > 0 else '0 c'} 1\nR1 b 0 1k\nX1 c b 0 {name}\n.tran 1u 1m", name)
        assert 0.5 < -sign * last(s, "v(c)") < 1.3


@pytest.mark.parametrize("name, volts, load, base, slowest", [
    ("MMBT2222AW", 10, 100, 1000, 0.5e-6), ("STD1802", 12, 12, 100, 3e-6),
    ("MJE13009", 100, 20, 5, 10e-6),
])
def test_switching(logic_sim, name, volts, load, base, slowest):
    s = run(f"V1 v 0 {volts}\nR1 v c {load}\nV2 g 0 PULSE(-5 5 1u 10n 10n 20u 100u)\nR2 g b {base}\n"
            f"Q1 c b 0 {name}\n.tran 0 40u 0 20n", name)
    t, y = s["v(c)"].t, s["v(c)"].y
    assert y[(t > 15e-6) & (t < 20e-6)].max() < 0.1 * volts
    assert y[t > 21.02e-6 + slowest].min() > 0.9 * volts
