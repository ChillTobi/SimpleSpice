"""Drawings: the file format, connections, and changes."""

import pytest

from simplespice.app import EXAMPLES
from simplespice.library import library, symbols
from simplespice.logic import NetlistError
from simplespice.schematic import Component, Flag, Schematic, Text, Wire, plain_value
from simplespice.symbols import ORIENTATIONS, mirrored, rotated, turn

PARTS = library().parts


def divider() -> Schematic:
    """V1 over R1 and R2."""
    d = Schematic()
    d.add_part(PARTS["voltage"], 0, 80, "R0", {"Value": "10"})
    d.add_part(PARTS["resistor"], 144, 80, "R0", {"Value": "1k"})
    d.add_part(PARTS["resistor"], 144, 208, "R0", {"Value": "4k"})
    d.add_wire((0, 96), (0, 64), (160, 64), (160, 96))
    d.add_wire((160, 176), (160, 224))
    d.flags += [Flag(0, 176, "0"), Flag(160, 304, "0"), Flag(160, 192, "mid")]
    d.texts.append(Text(0, 400, ".tran 1m", True))
    d.tidy()
    return d


@pytest.mark.parametrize("path", sorted(EXAMPLES.glob("*.asc")), ids=lambda p: p.stem)
def test_files_stay_the_same(path):
    text = path.read_text(encoding="utf-8")
    d = Schematic.parse(text)
    assert d.to_text() == text
    assert not d.netlist().warnings


def test_netlist():
    lines = divider().netlist().text.splitlines()
    assert "R1 N001 mid 1k" in lines and "R2 mid 0 4k" in lines and "V1 N001 0 10" in lines
    assert ".tran 1m" in lines


def test_rotation_is_clockwise():
    # to the right becomes down: y points down in drawings
    assert turn(1, 0, rotated("R0")) == (0, 1)
    for orientation in ORIENTATIONS:
        x, y = turn(3, 5, orientation)
        assert turn(3, 5, rotated(orientation)) == (-y, x)
        assert turn(3, 5, mirrored(orientation)) == (-x, y)


@pytest.mark.parametrize("change", [
    lambda d, ids: [d.rotate(ids) for _ in range(4)],
    lambda d, ids: [d.flip(ids, "x") for _ in range(2)],
    lambda d, ids: [d.flip(ids, "y") for _ in range(2)],
])
def test_turning_back(change):
    d = Schematic()
    d.add_part(PARTS["BC547"], 160, 160)
    before = d.to_text()
    change(d, {d.components[0].id})
    assert d.to_text() == before


def test_wires_follow_a_moved_part():
    d = divider()
    before = d.netlist().text
    r2 = next(c for c in d.components if c.name == "R2")
    d.move({r2.id}, 96, 32)
    d.tidy()
    lines = d.netlist().text.splitlines()
    assert "R1 N001 mid 1k" in lines and any(line.startswith("R2 mid ") for line in lines)
    assert all(w.a[0] == w.b[0] or w.a[1] == w.b[1] for w in d.wires)
    assert before != ""


def test_crossing_wires_are_not_connected():
    d = Schematic()
    d.add_wire((0, 32), (64, 32))
    d.add_wire((32, 0), (32, 64))
    d.tidy()
    nets = d.nets()
    assert nets[0, 32] != nets[32, 0]
    d.add_wire((32, 32), (96, 96))          # a wire that ends there connects them
    d.tidy()
    nets = d.nets()
    assert nets[0, 32] == nets[32, 0]


@pytest.mark.parametrize("old, new, symbol", [
    ("BC547", "BC557", "pnp"), ("BC856", "BC846", "npn"), ("BC547", "BSS138", "nmos"),
    ("BSS138", "BSS84", "pmos"), ("1N4148", "1N5819", "schottky")])
def test_symbol_changes_with_the_part(old, new, symbol):
    d = Schematic()
    comp = d.add_part(PARTS[old], 0, 0)
    d.exchange(comp, PARTS[new])
    assert comp.symbol == symbol and comp.part.id == new


def test_names_are_free():
    d = divider()
    assert d.add_part(PARTS["resistor"], 400, 0).name == "R3"
    d.remove({next(c.id for c in d.components if c.name == "R1")})
    assert d.add_part(PARTS["resistor"], 400, 0).name == "R1"


@pytest.mark.parametrize("change, message", [
    (lambda d: d.components.clear(), "empty"),
    (lambda d: setattr(d, "flags", []), "ground"),
    (lambda d: d.components[1].attributes.update(InstName="R2"), "R2"),
    (lambda d: d.components[1].attributes.update(Value="R"), "R1"),
    (lambda d: d.components[1].attributes.update(Value="-1k"), "cannot be negative"),
    (lambda d: d.components.append(Component("nosuch", 0, 0, "R0", {"InstName": "U1"})), "nosuch"),
])
def test_errors(change, message):
    d = divider()
    change(d)
    with pytest.raises(NetlistError, match=message):
        d.netlist()


def test_open_pin_is_reported():
    d = divider()
    d.add_part(PARTS["capacitor"], 400, 0, "R0", {"Value": "1u"})
    assert any("C1" in w for w in d.netlist().warnings)


@pytest.mark.parametrize("text, value", [
    ("4k7", "4.7k"), ("4,7k", "4.7k"), ("100nF", "100nF"), ("10µ", "10u")])
def test_plain_value(text, value):
    assert plain_value(text) == value


def test_wire_has_two_ends():
    assert Wire((0, 0), (16, 0)).a == (0, 0)


def test_symbols_beside_the_drawing(tmp_path):
    own = symbols().get("res")
    text = "Version 4\nLINE Normal 0 0 0 64\nSYMATTR Prefix R\nPIN 0 0 NONE 0\n" \
           "PINATTR SpiceOrder 1\nPIN 0 64 NONE 0\nPINATTR SpiceOrder 2\n"
    (tmp_path / "Res.asy").write_text(text)
    try:
        symbols().drawing_folder = tmp_path
        assert [(p.x, p.y) for p in symbols().get("res").pins] == [(0, 0), (0, 64)]
    finally:
        symbols().drawing_folder = None
    assert symbols().get("res") is own
