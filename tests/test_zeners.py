"""The Zener diodes of the BZX, BZV and BZT series do what their datasheets say."""
import re

import pytest
from test_library import last

from simplespice.library import library
from simplespice.simulate import simulate

SERIES = {
    "BZX55C": (37, 0.5, 75), "BZX79C": (37, 0.5, 75), "BZX84C": (42, 0.25, 75), "BZX85C": (34, 1.3, 75),
    "BZV55C": (37, 0.5, 75), "BZV85C": (33, 1.3, 75), "BZT52C": (34, 0.5, 51), "BZT03C": (41, 3, 300)}


def run(circuit, name):
    return simulate(f"t\n{circuit}\n{library().models_for([name])}\n.end")


@pytest.mark.parametrize("series", SERIES)
def test_series(series):
    count, watts, highest = SERIES[series]
    parts = [p for p in library().parts.values() if p.id.startswith(series) and "Rohm" not in p.info]
    assert len(parts) == count and max(p.specs["VZ"] for p in parts) == highest
    for part in parts:
        assert part.kind == "Zener diode" and part.specs["P"] == watts and part.package
        assert part.specs["VZ"] == float(part.id[6:].rstrip("L").replace("V", "."))


@pytest.mark.parametrize("name", [p.id for p in library().parts.values()
                                  if p.id[:6] in SERIES and "Rohm" not in p.info])
def test_voltage(logic_sim, name):
    part = library().parts[name]
    amps = float(re.search(r"at ([\d.]+) mA", part.info).group(1)) * 1e-3
    result = run(f"I1 0 k {amps}\nD1 0 k {name}\nI2 0 a 10m\nD2 a 0 {name}\n.tran 1u 10u", name)
    assert last(result, "V(k)") == pytest.approx(part.specs["VZ"], rel=0.01)
    assert 0.55 < last(result, "V(a)") < 0.95


@pytest.mark.parametrize("name, amps, largest, millivolts", [
    ("BZX55C5V1", 5e-3, 35, 0), ("BZX79C12", 5e-3, 25, 8), ("BZX84C75", 2e-3, 255, 81),
    ("BZX85C3V3", 80e-3, 20, -2.1), ("BZT52C6V2", 5e-3, 10, 2.05), ("BZT03C200", 5e-3, 500, 220)])
def test_resistance_and_drift(logic_sim, name, amps, largest, millivolts):
    k = run(f"I1 0 k PWL(0 {amps * 0.95} 10u {amps * 1.05})\nD1 0 k {name}\n"
            ".options reltol=1e-6\n.tran 1u 10u", name)["V(k)"].y
    assert 0.3 * largest < (k[-1] - k[0]) / (0.1 * amps) <= largest
    result = run(f"I1 0 k {amps}\nD1 0 k {name}\n.temp 25 75\n.tran 1u 10u", name)
    drift = (last(result, "V(k) 75°C") - last(result, "V(k) 25°C")) / 50
    assert drift * 1e3 == pytest.approx(millivolts, abs=0.35 + 0.05 * abs(millivolts))
