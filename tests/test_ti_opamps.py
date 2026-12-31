"""The op-amps of ti_opamps.lib: exact, as fast as their datasheets say, and within the supply."""

from pathlib import Path

import numpy as np
import pytest
from test_chips import test_opamps as as_in_the_datasheet
from test_library import last, run

import simplespice
from simplespice.library import library

FILE = Path(simplespice.__file__).parent / "library" / "ti_opamps.lib"
NAMES = [line.split()[1] for line in FILE.read_text(encoding="utf-8").splitlines()
         if line.startswith(".subckt")]
PARTS = {p.id: p for p in library().parts.values()}
ALIKE = {}                                      # one chip in several versions: test it once
for name, line in zip(NAMES, [x for x in FILE.read_text(encoding="utf-8").splitlines()
                              if x.startswith("X1")], strict=True):
    ALIKE.setdefault(line, name)


def test_every_model_is_in_the_catalogue():
    assert len(NAMES) == 511
    for name in NAMES:
        part = PARTS[name]
        assert part.kind == "Op-amp" and part.value == name
        assert part.specs["Vmin"] < part.specs["Vmax"]


@pytest.mark.parametrize("name", ALIKE.values())
def test_speed(logic_sim, name):
    tiny = PARTS[name].specs["GBW"] < 6e3                      # their output gives 0.2 mA at most
    as_in_the_datasheet(logic_sim, name, "1Meg" if tiny else "10k")


@pytest.mark.parametrize("name", ALIKE.values())
def test_output_and_supply_current(logic_sim, name):
    """At the smallest and the largest supply voltage the output stays between the rails."""
    line = next(x for x, n in ALIKE.items() if n == name)
    values = dict(pair.split("=") for pair in line.split()[7:])
    part = PARTS[name]
    for volts in (part.specs["Vmin"], part.specs["Vmax"]):
        for level in (0.4, 0.6):
            s = run(f"V1 vcc 0 {volts}\nVi i 0 {level * volts}\nVr r 0 {volts / 2}\n"
                    f"X1 i r vcc 0 o {name}\nRl o 0 100Meg\n.tran 1u", name)
            out = last(s, "v(o)")
            most = min(volts / 2, volts - float(values["Hi"].replace("m", "e-3")))
            assert out > most - 0.05 if level > 0.5 else out < volts / 2, (volts, level)
            assert -0.01 <= out <= volts + 0.01
    amps = float(values["Iq"].replace("u", "e-6")) + 50e-6 / float(values["Ro"])
    half = min(part.specs["Vmax"], 30) / 2
    s = run(f"V1 vcc 0 {half}\nV2 vee 0 {-half}\nX1 0 o vcc vee o {name}\n.tran 1u", name)
    assert -last(s, "i(v1)") == pytest.approx(amps, rel=0.1, abs=0.4e-6)
    assert np.abs(last(s, "v(o)")) < 0.005
