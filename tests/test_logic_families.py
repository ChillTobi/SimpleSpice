"""74AHC, 74AHCT, 74AC, 74ACT, 74LV, 74LVC and 74LS: they do what the 74HC parts do, with their own
delays and levels. test_74hc.py checks those against the truth tables."""

import random

import numpy as np
import pytest
from test_74hc import drive, generator

from simplespice.library import library
from simplespice.simulate import simulate

MAKER = generator()
PARTS = [(series, part) for series in MAKER.FAST for part in series.delays]
# they have tests of their own
NOT_ALIKE = {"123", "166", "221", "245", "640", "4051", "4052", "4053", "4066", *MAKER.OPEN_DRAIN}
PLAIN = [series for series in MAKER.FAST if "00" in series.delays]
STEPS = 45


def by_name(value):
    return value.name if hasattr(value, "name") else None


def supply(series):
    return float(series.usual)


def test_every_part_is_in_the_catalogue():
    names = {series.name + part for series, part in PARTS}
    assert len(names) == len(PARTS) == 344
    parts = library().parts
    assert names <= set(parts) and all(parts[n].value == n for n in names)
    for name in names:
        assert name.lower() in library().models


def stimulus(name):
    """One input after the other, so that no two change at the same time."""
    pins = library().models[name.lower()].split("params:")[0].split()[2:]
    text = library().models[name.lower()].lower()
    inputs = [pin for pin in pins if f"\nr{pin} {pin} 0 100meg".lower() in text]
    chance = random.Random(name[-3:])
    now = {pin: chance.randint(0, 1) for pin in inputs}
    if name == "74HC688":                                   # equal, one bit off, equal again ...
        now = dict.fromkeys(inputs, 0)
        order = [pin for pin in inputs for _ in (0, 1)]
        return pins, inputs, [now, *(now | {pin: 1 - i % 2} for i, pin in enumerate(order))]
    # an input that switches everything off or clears it is mostly at its other level
    rare = {"OE", "OE1", "OE2", "CLR", "PRE", "SRCLR", "RCLR", "G", "EI", "LD"} & set(inputs)
    clocks = {"CLK", "SRCLK", "RCLK", "LE", "UP", "DOWN", "CKA", "CKB"} & set(inputs)
    active = {pin: 1 if pin == "OE" and name.endswith("126") else 0 for pin in rare}
    steps = [now | {pin: active[pin] for pin in rare}]
    for i in range(STEPS):
        now = dict(steps[-1])
        off = [pin for pin in rare if now[pin] == active[pin] and pin in ("CLR", "PRE", "SRCLR", "LD")]
        if off and i % 9 < 7:
            pin = off[0]
        elif clocks and i % 2:
            pin = chance.choice(sorted(clocks))
        else:
            pin = chance.choice(inputs if i % 6 == 0 else sorted(set(inputs) - rare) or inputs)
        now[pin] = 1 - now[pin]
        steps.append(now)
    return pins, inputs, steps


@pytest.mark.parametrize("series, part", [
    p for p in PARTS if p[1] not in NOT_ALIKE and p[1] in MAKER.HC.delays], ids=by_name)
def test_like_74hc(logic_sim, series, part):
    pins, inputs, steps = stimulus("74HC" + part)
    outputs = [pin for pin in pins if pin not in inputs]
    volts = supply(series)
    new = drive(series.name + part, steps, volts, f"VCC={volts}")
    old = drive("74HC" + part, steps)
    changes = 0
    for pin in outputs:
        levels = [old(pin, i) > 2.5 for i in range(len(steps))]
        assert [new(pin, i) > volts * 0.4 for i in range(len(steps))] == levels, pin
        changes += len(set(levels)) - 1
    assert changes, "nothing happened in this test"


@pytest.mark.parametrize("series", [s for s in MAKER.FAST if "245" in s.delays], ids=by_name)
def test_both_directions(logic_sim, series):
    volts = supply(series)
    steps = [{"DIR": 1, "OE": 0, "A2": 1}, {"A2": 0}, {"A2": 1}]
    read = drive(series.name + "245", steps, volts, f"VCC={volts}")
    assert [read("B2", i) > volts * 0.4 for i in range(3)] == [True, False, True]
    steps = [{"DIR": 0, "OE": 0, "B2": 1}, {"B2": 0}, {"B2": 1}, {"OE": 1}]
    read = drive(series.name + "245", steps, volts, f"VCC={volts}", extra="Rd A2 0 1k")
    assert [read("A2", i) > volts * 0.4 for i in range(4)] == [True, False, True, False]


@pytest.mark.parametrize("series, part", [
    (s, p) for s in PLAIN for p in ("00", "04", "86", "125") if p in s.delays], ids=by_name)
def test_delay_with_50_pf(logic_sim, series, part):
    volts = supply(series)
    rest = {"00": {"B": 1}, "86": {"B": 1}, "125": {"OE": 0}}.get(part, {})
    ref = {"1.3": 1.3, "1.4": 1.4, "1.5": 1.5}.get(series.ref, volts / 2)
    read = drive(series.name + part, [{"A": 0} | rest, {"A": 1}, {"A": 0}], volts, f"VCC={volts}",
                 extra="CL Y 0 " + ("15p" if series.name == "74LS" else "50p"))
    y = read.signals["v(y)"]
    middle = (volts - 1.6 if series.name == "74LS" else volts) / 2
    crossed = [t for t, a, b in zip(y.t[1:], y.y, y.y[1:]) if (a - middle) * (b - middle) <= 0 != b - a]
    wanted = series.delays[part]
    wanted = wanted[0] if isinstance(wanted, tuple) else wanted
    # the input needs 2 ns for its edge
    starts = [200e-9 + 2e-9 * ref / volts, 400e-9 + 2e-9 * (1 - ref / volts)]
    found = [(t - s) * 1e9 for t, s in zip(crossed, starts)]
    assert len(crossed) == 2 and found == pytest.approx([wanted] * 2, rel=0.15, abs=0.35)


@pytest.mark.parametrize("name, supply, low, high", [
    ("74AHC04", 5, 2.3, 2.7), ("74AHCT04", 5, 1.2, 1.6), ("74AC04", 5, 2.3, 2.7),
    ("74ACT04", 5, 1.3, 1.7), ("74LVC04", 3.3, 1.5, 1.8), ("74LS04", 5, 1.1, 1.5)])
def test_where_the_inputs_switch(logic_sim, name, supply, low, high):
    for level, wanted in ((low, 1), (high, 0)):
        result = simulate(f"t\nV1 a 0 {level}\nX1 a y {name} VCC={supply}\nR1 y 0 1Meg\n"
                          f"{library().models_for({name})}\n.tran 1u\n.end")
        y = next(s for s in result.signals if s.name == "V(y)").y[-1]
        assert (y > supply * 0.4) == bool(wanted)


def test_ls_levels(logic_sim):
    """An open input is high, a low one gives current, and a high output is at 3.4 V."""
    result = simulate("t\nV1 b 0 5\nX1 a b y 74LS00\nVs c 0 0.4\nX2 c b z 74LS00\nR1 y 0 1Meg\n"
                      f"R2 z 0 10k\n{library().models_for({'74LS00'})}\n.tran 1u\n.end")
    ends = {s.name: s.y[-1] for s in result.signals}
    assert ends["V(a)"] > 2 and ends["V(y)"] < 0.1 and ends["V(z)"] == pytest.approx(3.38, abs=0.05)
    assert ends["I(Vs)"] == pytest.approx(0.24e-3, rel=0.05)


@pytest.mark.parametrize("name, volts, warned", [
    ("74LS00", 5, False), ("74LS00", 3.3, True), ("74AHC00", 3.3, False), ("74AC00", 6, False),
    ("74ACT00", 3.3, True), ("74LVC00", 5, True), ("74LVC2G00", 5, False), ("74LVC1G00", 5, False)])
def test_supply(logic_sim, name, volts, warned):
    result = simulate(f"t\nV1 a 0 1\nX1 a a y {name} VCC={volts}\nR1 y 0 1Meg\n"
                      f"{library().models_for({name})}\n.tran 1u\n.end")
    assert bool(result.warnings) == warned


@pytest.mark.parametrize("name, factor", [("74LS123", 0.45), ("74AHC123", 1), ("74AHCT123", 1)])
def test_one_shot(logic_sim, name, factor):
    read = drive(name, [{"A": 0, "B": 0, "CLR": 1}, {"B": 1}, *[{"B": 0}] * 38],
                 extra="Rt vr RC 10k\nVr vr 0 5\nCt RC 0 300p", slot=200)
    q = read.signals["v(q)"]
    high = np.trapezoid((q.y > 1.7).astype(float), q.t)
    assert high == pytest.approx(factor * 3e-6, rel=0.12)
