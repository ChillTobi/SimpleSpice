"""Warnings about the supply voltage of the parts."""

import pytest

from simplespice.library import library
from simplespice.simulate import simulate


def warnings(circuit, *models):
    return simulate(f"t\n{circuit}\n.tran 10u\n{library().models_for(set(models))}\n.end").warnings


def buffer(name, positive, negative=0.0, line="XU1 in o p n o {}"):
    return warnings(f"Vp p 0 {positive}\nVn n 0 {negative}\nVin in 0 {(positive + negative) / 2}\n"
                    f"R1 o 0 10k\n{line.format(name)}", name)


def test_too_much():
    text, = buffer("OPA365", 15, -15)
    assert "U1 (OPA365)" in text and "30 V" in text and "at most 5.5 V" in text


def test_too_little():
    text, = buffer("OPA192", 3.3)
    assert "only 3.3 V" in text and "at least 4.5 V" in text


@pytest.mark.parametrize("name, positive, negative", [
    ("OPA365", 5.5, 0), ("OPA365", 2.5, -2.5), ("OPA192", 18, -18), ("OPA192", 5, 0)])
def test_allowed_supplies(name, positive, negative):
    assert buffer(name, positive, negative) == []


def test_a_continued_line_in_small_letters():
    assert len(buffer("OPA365", 12, line="xu1 IN o P\n+ n o {}")) == 1


def test_a_peak_is_too_much():
    text, = warnings("Vp p 0 PULSE(5 12 4u 1n 1n 1u 1)\nVin in 0 2\nX1 in o p 0 o OPA365\n"
                     "R1 o 0 10k", "OPA365")
    assert "X1" in text and "12 V" in text


def test_own_model_with_the_same_name():
    circuit = (".subckt OPA365 a b\nR1 a b 1k\n.ends\nV1 a 0 100\nX1 a 0 OPA365")
    assert warnings(circuit) == []


def test_other_parts():
    text, = warnings("Vin in 0 50\nX1 in a o LM317\nR1 o a 240\nR2 a 0 240\nR3 o 0 1k", "LM317")
    assert "between IN and OUT" in text and "at most 40 V" in text
    text, = warnings("Vin in 0 45\nX1 in 0 o LM7805\nR1 o 0 1k", "LM7805")
    assert "at most 35 V" in text


@pytest.mark.parametrize("name, supply, count", [
    ("74HC00", 5, 0), ("74HC00", 9, 1), ("74HCT00", 3.3, 1), ("74HCT00", 5, 0), ("74HC00", 3.3, 0)])
def test_74hc(logic_sim, name, supply, count):
    assert len(warnings(f"V1 a 0 0\nXU1 a a y {name} VCC={supply}\nR1 y 0 1k", name)) == count


def test_every_supply_names_its_pins():
    parts = [p for p in library().parts.values() if p.supply]
    assert len(parts) > 30
    for part in parts:
        one, two, low, high = part.supply.split()
        header = library().models[part.value.lower()].split("\n")[0].lower().split()
        assert one in header and two in header and float(low) < float(high)
