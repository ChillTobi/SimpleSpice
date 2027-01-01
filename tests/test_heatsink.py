"""The estimate of heat sinks and packages."""

import pytest

from simplespice.heat import settings, thermal
from simplespice.heatsink import LAYERS, MATERIALS, PACKAGES, HeatSink, parse
from simplespice.library import library
from simplespice.simulate import simulate


def test_dimensions():
    sink = parse("material=copper size=100x50x2 fins=5x20x1")
    assert sink.volume == pytest.approx(10 + 5)
    assert sink.mass == pytest.approx(15 * 8.93) and sink.capacity == pytest.approx(51.6, rel=0.01)
    assert sink.surface == pytest.approx((2 * (5000 + 200 + 100) + 2 * 5 * 20 * 51) / 100)
    assert parse("size=100x50x2 area=321").surface == 321


@pytest.mark.parametrize("text", [
    "5", "material=copper size=100x50x2 fins=5x20x1 layer=pad",
    "material=steel size=30x40x1.5 area=60 layer=mica thickness=0.05 conductivity=0.6"])
def test_text_there_and_back(text):
    assert str(parse(text)) == text


@pytest.mark.parametrize("text, reason", [
    ("material=wood", "not known"), ("size=5x5", "three numbers"), ("size=0x5x1", "larger than 0"),
    ("fins=60x10x1", "do not fit"), ("color=red", "not known"), ("-3", "negative"),
    ("area=-1", "larger than 0"), ("area=x", "not a number"), ("conductivity=0", "larger than 0")])
def test_nonsense_is_refused(text, reason):
    with pytest.raises(ValueError, match=reason):
        parse(text)


@pytest.mark.parametrize("text, watts, low, high", [
    ("size=50x50x3", 5, 14, 24),                                # small plate
    ("material=aluminium-black size=100x100x2", 10, 3.5, 6),    # black plate of 100 cm²
    ("material=aluminium-black size=100x100x5 fins=12x35x2", 30, 1, 2.5)])
def test_usual_sizes(text, watts, low, high):
    sink = parse(text)
    assert low < sink.warmth(watts) / watts < high
    assert sink.loss(sink.warmth(watts)) == pytest.approx(watts, rel=1e-6)


def test_what_makes_it_better():
    def rise(text):
        return parse(text).rise(10, 150)
    plain = rise("size=80x80x2")
    assert rise("size=120x80x2") < plain and rise("size=80x80x2 fins=8x20x1") < plain
    assert rise("material=aluminium-black size=80x80x2") < plain < rise("material=steel size=80x80x2")
    assert rise("size=80x80x2 area=300") < plain < rise("size=80x80x2 area=80")
    assert plain < rise("size=80x80x2 layer=pad") < rise("size=80x80x2 layer=softpad")
    assert rise("size=80x80x2 layer=pad thickness=0.5") > rise("size=80x80x2 layer=pad")
    # so close that the air does not get through
    assert rise("size=80x80x2 fins=50x20x1") > rise("size=80x80x2 fins=10x20x1")


def test_every_combination_works():
    for material in MATERIALS:
        for layer in LAYERS:
            for package in PACKAGES.values():
                sink = HeatSink(material=material, layer=layer)
                # tape on less than 2 mm², as of a 0603 resistor, lets little heat through
                assert 0 < sink.rise(1, package.area) < 200 * max(1, 2 / package.area)
    for part in library().parts.values():
        assert not part.thermal or part.package in PACKAGES, part.id


def test_lines_in_the_netlist(logic_sim):
    circuit = ("t\nV1 d 0 30\nVg g 0 10\nR1 d x 3\nM1 x g 0 0 IRF540N\n.tran 0 1m\n{}\n"
               + library().models_for(["IRF540N"]) + "\n.end")
    result = simulate(circuit.format("*@heating\n*@package M1 TO-247\n*@heatsink M1 "
                                     "material=aluminium-black size=100x100x3"))
    data = result.thermal["M1"]
    assert not result.warnings and data.case == 0.7 and data.contact == 250
    watts = float(result["P(M1)"].y[-1])
    assert result.rises["", "M1"] == pytest.approx(data.rise(watts), abs=1)
    assert 20 < data.rise(watts) < 60
    result = simulate(circuit.format("*@package M1 cardboard\n*@heatsink M1 material=wood"))
    text = "\n".join(result.warnings)
    assert "'cardboard' is not known" in text and "heat sink of M1 is left out" in text


def test_settings():
    found = settings("*@package Q1 to-220 insulated\n*@heatsink Q2 3")
    assert found.packages == {"q1": "TO-220 insulated"} and found.sinks["q2"].fixed == 3
    assert thermal("Q1", "TIP41C", found).case == 3.5
    assert thermal("Q3", "TIP41C", found).case == 1.9
