"""MOSFETs of several makers and diodes of Rohm: they behave as their values say."""
import re

import pytest
from test_library import last

from simplespice.library import library
from simplespice.simulate import simulate

PARTS = library().parts.values()
MOSFETS = [p for p in PARTS if "drain current is not known" in p.info]
DIODES = [p for p in PARTS if "of Rohm" in p.info and p.category in ("Diodes", "Zener diodes")]


def run(circuit, name):
    return simulate(f"t\n{circuit}\n{library().models_for([name])}\n.end")


def test_all_are_there():
    assert len(MOSFETS) == 1098 and len(DIODES) == 790
    makers = {re.search(r"MOSFET of ([^,]+),", p.info)[1] for p in MOSFETS}
    assert {"Infineon", "IR", "Vishay", "AOS", "Fairchild", "NXP", "Rohm", "Renesas"} <= makers
    assert all("ID" not in p.specs and len(p.specs) == 4 for p in MOSFETS)


@pytest.mark.parametrize("part", MOSFETS, ids=lambda p: p.id)
def test_gate_charge(logic_sim, part):
    """A constant current into the gate, until it has the voltage that belongs to the charge."""
    sign = 1 if part.kind[0] == "N" else -1
    goal = float(re.search(r"C at ([\d.]+) V", part.info)[1])
    charge, supply = part.specs["Qg"], part.specs["VDS"] / 2
    load = 50 * part.specs["RDSon"] * supply
    s = run(f"V1 v 0 {sign * supply}\nR1 v d {load}\nI1 0 g {sign * charge / 1e-6}\nR2 g 0 1G\n"
            f"M1 d g 0 0 {part.value}\n.ic v(g)=0\n.tran 10n 1.7u 0 10n uic", part.value)["V(g)"]
    reached = next((t for t, v in zip(s.t, s.y) if sign * v >= goal), 9)
    assert 0.75 < reached / 1e-6 < 1.35, reached


@pytest.mark.parametrize("part", [p for p in DIODES if p.kind == "Zener diode"], ids=lambda p: p.id)
def test_zener_voltage(logic_sim, part):
    volts, amps, unit = re.search(r"([\d.]+) V at ([\d.]+) ([mµ]?)A", part.info).groups()
    amps = float(amps) * {"m": 1e-3, "µ": 1e-6, "": 1}[unit]
    s = run(f"I1 0 k {amps}\nD1 0 k {part.value}\n.tran 1u 10u", part.value)
    assert last(s, "V(k)") == pytest.approx(float(volts), rel=0.03)
    assert float(volts) == pytest.approx(part.specs["VZ"], rel=0.12)


@pytest.mark.parametrize("name, share", [("BZX84C18VLY", 0.74e-3), ("BZX84C20VLY", 0.77e-3)])
def test_zener_drift(logic_sim, name, share):
    """Above 6 V the voltage of a Zener diode rises with the temperature."""
    s = run(f"I1 0 k 5m\nD1 0 k {name}\n.temp 25 75\n.tran 1u 10u", name)
    cold, hot = last(s, "V(k) 25°C"), last(s, "V(k) 75°C")
    assert (hot / cold - 1) / 50 == pytest.approx(share, rel=0.1)
