"""The MOSFETs switch as its datasheets say."""
import re

import numpy as np
import pytest
from test_library import last, run

from simplespice.library import library

PARTS = library().parts
FITTED = ["IRFZ34N", "IRF540", "IRFB4310", "AO3409", "SI2302CDS", "STP4NK60Z", "SPP20N60C3",
          "IPP045N10N3", "FQP17P10", "CSD18536KCS", "IRFPG50",
          "IRF840", "STP10NK60ZFP", "IRF9540N", "IRF4905", "AO4407A", "IRFB4110"]


@pytest.mark.parametrize("name", FITTED)
def test_gate_charge(logic_sim, name):
    part = PARTS[name]
    sign, charge = (1 if part.kind[0] == "N" else -1), part.specs["Qg"]
    gate = min(10, float(re.search(r"Ω at ([\d.]+) V", part.info)[1]))
    supply = min(part.specs["VDS"] / 2, 200)
    # a driver charges the gate through a resistor, the integral of its current is the charge
    s = run(f"V1 v 0 {sign * supply}\nR1 v d {5 * supply / part.specs['ID']}\n"
            f"VG p 0 PULSE(0 {sign * gate} 2u 10n 10n 200u 400u)\nR2 p g {gate * 4e-6 / charge}\n"
            f"M1 d g 0 0 {name}\n.tran 0 80u 0 200n", name)
    amps = s["i(vg)"]
    assert abs(np.trapezoid(amps.y, amps.t)) == pytest.approx(charge, rel=0.4)
    assert abs(last(s, "v(d)")) < 0.1 * supply


@pytest.mark.parametrize("name, same", [
    ("IRFR024", "IRFZ24"), ("STF26NM60N", "STP26NM60N"), ("IRFS7430", "IRFB7430")])
def test_other_package(name, same):
    part, other = PARTS[name], PARTS[same]
    assert part.specs["VDS"] == other.specs["VDS"] and part.specs["RDSon"] == other.specs["RDSon"]
    assert part.package != other.package and part.thermal != other.thermal


def test_enough_of_them():
    kinds = [part.kind for part in PARTS.values()]
    assert kinds.count("N-MOSFET") > 500 and kinds.count("P-MOSFET") > 140
