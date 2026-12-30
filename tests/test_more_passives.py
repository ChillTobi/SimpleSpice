"""Inductors and electrolytic capacitors of Coilcraft, Bourns, KEMET, Nichicon and others."""

import re

import pytest

from simplespice.library import library

MAKERS = ("Coilcraft", "Bourns", "Sumida", "Coiltronics", "KEMET", "Toko", "TDK", "Pulse", "Nichicon",
          "Panasonic", "Chemi-Con", "Rubycon", "AVX", "Sanyo")
PARTS = [p for p in library().parts.values() if p.title.startswith(MAKERS)]


@pytest.mark.parametrize("maker", MAKERS)
def test_maker_is_there(maker):
    found = [p for p in PARTS if p.title.startswith(maker + " ")]
    assert len(found) >= 10
    for part in found:
        assert part.info.startswith(maker) and len(part.specs) == 3, part.id
        assert all(value > 0 for value in part.specs.values()), part.id


def test_the_number_of_a_part_gives_its_inductance():
    """The code 103 in the number of a Coilcraft part is 10 000 nH, 100 is 10 µH at Bourns."""
    checked = 0
    for part in PARTS:
        unit = {"Coilcraft": 1e-9, "Bourns": 1e-6}.get(part.title.split()[0])
        code = re.search(r"-(\d\d)(\d)(?!\d)", part.title.split()[1])
        if unit and code:
            checked += 1
            nominal = int(code[1]) * 10 ** int(code[2]) * unit
            assert part.specs["Lnom"] == pytest.approx(nominal, rel=0.26), part.id
    assert checked > 500
