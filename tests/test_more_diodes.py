"""Families of silicon and Schottky diodes are complete, and both diodes of a pair work."""
import pytest
from test_library import last

from simplespice.library import library
from simplespice.simulate import simulate

FAMILIES = {
    "1N540": 9, "1N539": 9, "10A": 7, "P600": 7, "RL20": 7, "BY25": 5, "UF540": 9, "SF1": 5, "SF3": 5,
    "EGP": 10, "RGP": 16, "PR100": 5, "BYV2": 11, "BYW5": 5, "BYG": 8, "SK1": 4, "SK3": 5, "SK5": 2,
    "SR10": 5, "SR30": 5, "SR50": 5, "SL": 7, "PMEG": 18, "C3D": 6, "C4D": 4, "IDH": 4}


def run(circuit, name):
    return simulate(f"t\n{circuit}\n{library().models_for([name])}\n.end")


@pytest.mark.parametrize("start", FAMILIES)
def test_family(start):
    parts = [p for p in library().parts.values() if p.id.startswith(start) and p.category == "Diodes"]
    assert len(parts) == FAMILIES[start], [p.id for p in parts]


PAIRS = [p.id for p in library().parts.values() if p.kind.startswith("Diode pair")]


@pytest.mark.parametrize("name", PAIRS)
def test_pair(logic_sim, name):
    part = library().parts[name]
    amps, volts = part.specs["IF"], part.specs["VF"]
    lines = {
        "diodes_ck": (f"X1 a x 0 {name}", f"X2 x2 b 0 {name}"),
        "diodes_ca": (f"X1 0 x a {name}", f"X2 x2 0 b {name}"),
        "diodes_series": (f"X1 x a 0 {name}", f"X2 0 x2 b {name}")}
    result = run(f"I1 0 a {amps}\nI2 0 b {amps}\n" + "\n".join(lines[part.symbol])
                 + "\nR1 x 0 1G\nR2 x2 0 1G\n.tran 1u 10u", name)
    assert last(result, "V(a)") == pytest.approx(volts, abs=0.03)
    assert last(result, "V(b)") == pytest.approx(volts, abs=0.03)


@pytest.mark.parametrize("name, fast", [("M7", False), ("UF5408", True), ("SF38", True), ("SK34", True),
                                        ("C3D10060A", True), ("BY255", False)])
def test_reverse_recovery(logic_sim, name, fast):
    """A mains rectifier still conducts for a while after the voltage has turned, a fast one does not."""
    amps = library().parts[name].specs["IF"]
    result = run(f"V1 in 0 PULSE({20} {-20} 5u 10n 10n 5u 20u)\nR1 in a {20 / amps}\nD1 a 0 {name}\n"
                 ".tran 0 9u 0 10n", name)
    current = result["I(D1)"]
    held = current.t[(current.t > 5.02e-6) & (current.y < -0.5 * amps)]
    time = held[-1] - 5.02e-6 if len(held) else 0
    assert time < 0.3e-6 if fast else time > 0.8e-6
