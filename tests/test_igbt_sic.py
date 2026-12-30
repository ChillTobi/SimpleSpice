"""The IGBTs and the silicon carbide MOSFETs switch as their datasheets say."""
import re

import numpy as np
import pytest
from test_library import last, run

from simplespice.library import library

PARTS = library().parts


@pytest.mark.parametrize("name, amps, volts, ohms, energy", [
    ("FGH40N60SMD", 40, 400, 6, 260e-6), ("STGW40H120DF2", 40, 600, 10, 1.32e-3),
    ("STGP14NC60KD", 7, 390, 10, 155e-6), ("NGTB40N120FL2W", 40, 600, 10, 1.1e-3),
    ("HGTG30N60A4D", 30, 390, 3, 240e-6), ("IKW40N120H3", 40, 600, 12, 1.2e-3)])
def test_turn_off_loss(logic_sim, name, amps, volts, ohms, energy):
    """The current of an IGBT has a tail, it causes most of the loss."""
    s = run(f"V1 p 0 {volts}\nL1 p c 2m IC={amps}\nD1 c p DF\n.model DF D(Is=1e-12 N=.5 Cjo=1p)\n"
            f"VG d 0 PWL(0 15 3u 15 3.02u 0)\nRg d g {ohms}\nX1 c g e {name}\nVe e 0 0\n"
            ".tran 0 9u 0 2n uic", name)
    c, i = s["v(c)"], s["i(ve)"]
    after = c.t > 2.9e-6
    assert np.trapezoid((c.y * i.y)[after], c.t[after]) == pytest.approx(energy, rel=0.1)


@pytest.mark.parametrize("name", [
    "NTHL045N065SC1", "NTHL080N120SC1", "SCT30N120", "NTHL022N120M3S", "NTHL060N090SC1",
    "SCT040W120G3-4", "SCT1000N170", "SCTW100N65G2AG", "C3M0075120D", "IMW120R060M1H", "SCT3080KL"])
def test_gate_charge_of_silicon_carbide(logic_sim, name):
    part = PARTS[name]
    high, low = re.search(r"with (\d+) V and 0 V(?: to (-?\d+) V)?", part.info).groups()
    high, low = float(high), float(low or 0)
    if name == "SCT30N120":
        low = 0.0       # the datasheet starts at 0 V
    supply = {650: 400, 900: 450, 1200: 800, 1700: 1000}[part.specs["VDS"]]
    charge = part.specs["Qg"]
    s = run(f"V1 v 0 {supply}\nR1 v d {2 * supply / part.specs['ID']}\n"
            f"VG p 0 PWL(0 {low} 1u {low} 1.01u {high})\nR2 p g {(high - low) * 2e-6 / charge}\n"
            f"M1 d g 0 0 {name}\n.tran 0 25u 0 20n", name)
    amps = s["i(vg)"]
    after = amps.t > 1e-6
    assert abs(np.trapezoid(amps.y[after], amps.t[after])) == pytest.approx(charge, rel=0.15)
    assert last(s, "v(d)") < 0.02 * supply


def test_enough_of_them():
    parts = list(PARTS.values())
    assert sum(part.kind == "IGBT" for part in parts) > 100
    assert sum("SiC N-MOSFET" in part.info for part in parts) > 80
