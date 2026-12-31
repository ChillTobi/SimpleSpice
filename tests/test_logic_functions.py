"""Logic functions of the 74 series that came with the 74LV family: inverting buffers and
registers, open drain gates, counters of two parts, shift registers and decoders with latches."""

import random

import numpy as np
import pytest
from test_74hc import bits, check, drive, generator
from test_more_logic import number

from simplespice.library import library
from simplespice.simulate import simulate

MAKER = generator()
SERIES = {series.name: series for series in (MAKER.HC, MAKER.HCT, MAKER.CD, *MAKER.FAST)}
Q8 = [f"Q{i}" for i in range(8)]
D8 = [f"D{i}" for i in range(8)]
Q4 = ["QA", "QB", "QC", "QD"]
BOTH = ("74HC", "74HCT")


def options(name):
    if name.startswith("CD"):
        return {"high": 15.0, "params": "VCC=15", "slot": 800}
    volts = next(float(s.usual) for s in sorted(SERIES.values(), key=lambda s: -len(s.name))
                 if name.startswith(s.name))
    return {"high": volts, "params": f"VCC={volts}"}


def middle(name):
    return options(name)["high"] * 0.45


def having(part, *without):
    return [name + part for name, s in SERIES.items() if part in s.delays and name not in without]


@pytest.mark.parametrize("name", [n for p in MAKER.OPEN_DRAIN for n in having(p)])
def test_open_drain(logic_sim, name):
    """With a pull-up resistor to another voltage. It only ever pulls low."""
    kind, inverted, count = MAKER.OPEN_DRAIN[name[-2:]]
    pins = "AB"[:count]
    steps = [bits(i, pins) for i in range(2 ** count)] * 2
    read = drive(name, steps, **options(name), extra="Rup Y up 1k\nVup up 0 5.4")
    for i, step in enumerate(steps):
        value = all(step.values()) != inverted
        assert read("Y", i) == pytest.approx(5.4 if value else 0, abs=0.3), (i, step)


def test_two_open_drains_on_one_wire(logic_sim):
    read = drive("74HC03", [{"A": 1, "B": 0}, {"B": 1}, {"B": 0}],
                 extra="Rup Y 0 1Meg\nR2 Y up 2k\nVup up 0 5\nX2 v v Y 74HC03\n"
                       "V2 v 0 PWL(0 0 400n 0 405n 5)")
    assert [read("Y", i) > 2.5 for i in range(3)] == [True, False, False]


@pytest.mark.parametrize("name", having("540"))
def test_inverting_buffers(logic_sim, name):
    pins = [f"A{i}" for i in range(8)]
    steps = [bits(v, pins) | {"OE1": 0, "OE2": 0} for v in (0, 0x5A, 0xFF, 0xA5)]
    steps += [{"OE1": 1}, {"OE1": 0, "OE2": 1}, {"OE2": 0}]
    read = drive(name, steps, **options(name))
    outs = [f"Y{i}" for i in range(8)]
    high = options(name)["high"] * 0.9
    assert [number(read, outs, i, high) for i in range(4)] == [255, 0xA5, 0, 0x5A]
    assert number(read, outs, 6, high) == 0x5A
    for i in (4, 5):
        assert all(read(pin, i) < 0.4 for pin in outs)         # off, the load pulls to 0


@pytest.mark.parametrize("name", having("640"))
def test_inverting_transceiver(logic_sim, name):
    high = options(name)["high"]
    text = "\n".join(f"R{i} A{i} in{i} 1k\nVi{i} in{i} 0 {high * (i % 2)}" for i in range(8))
    read = drive(name, [{"DIR": 1, "OE": 0}, {"OE": 1}], **options(name), load="2k", extra=text)
    assert [read(f"B{i}", 0) > middle(name) for i in range(8)] == [i % 2 == 0 for i in range(8)]
    assert all(read(f"B{i}", 1) < 0.6 for i in range(8))
    back = drive(name, [{"DIR": 0, "OE": 0}], **options(name), load="2k",
                 extra=text.replace("A", "B"))
    assert [back(f"A{i}", 0) > middle(name) for i in range(8)] == [i % 2 == 0 for i in range(8)]


@pytest.mark.parametrize("name", [n for p in ("533", "534", "563", "564") for n in having(p)])
def test_inverting_registers(logic_sim, name):
    latch = name[-3:] in ("533", "563")
    clock = "LE" if latch else "CLK"
    steps = [bits(0x35, D8) | {clock: 0, "OE": 0}, {clock: 1}, bits(0xC1, D8), {clock: 0},
             bits(0xFF, D8), {"OE": 1}, {"OE": 0}]
    read = drive(name, steps, **options(name))
    high = middle(name) * 2
    values = [number(read, Q8, i, high) for i in range(1, 7)]
    after = 0x3E if latch else 0xCA
    assert values == [0xCA, after, after, after, 0, after]


@pytest.mark.parametrize("name", having("158", "74LS") + having("258"))
def test_inverting_multiplexers(logic_sim, name):
    off = "OE" if name.endswith("258") else "G"
    steps = [bits(i, ("A", "B", "S")) | {off: 0} for i in range(8)] + [{"A": 0, "B": 0, off: 1}]
    read = drive(name, steps, **options(name))
    levels = [read("Y", i) > middle(name) for i in range(9)]
    # off: the 158 is high, the 258 lets go
    assert levels == [not (s["B"] if s["S"] else s["A"]) for s in steps[:8]] + [off == "G"]


@pytest.mark.parametrize("name", having("253"))
def test_multiplexer_253(logic_sim, name):
    steps = [bits(1 << n if one else 15 - (1 << n), [f"D{i}" for i in range(4)])
             | bits(n, "AB") | {"OE": 0} for n in range(4) for one in (0, 1)] + [{"OE": 1}]
    read = drive(name, steps, **options(name))
    assert [read("Y", i) > middle(name) for i in range(9)] == [False, True] * 4 + [False]


@pytest.mark.parametrize("name", having("368"))
def test_strong_inverter(logic_sim, name):
    check(name, [{"A": 0, "OE": 0}, {"A": 1}, {"A": 0, "OE": 1}], [{"Y": 1}, {"Y": 0}, {"Y": 0}])


@pytest.mark.parametrize("name", having("377"))
def test_register_with_enable(logic_sim, name):
    steps = [bits(0x96, D8) | {"CLK": 0, "G": 0}, {"CLK": 1}, bits(0x0F, D8) | {"CLK": 0, "G": 1},
             {"CLK": 1}, {"CLK": 0, "G": 0}, {"CLK": 1}]
    read = drive(name, steps, **options(name))
    values = [number(read, Q8, i, middle(name) * 2) for i in range(1, 6)]
    assert values == [0x96, 0x96, 0x96, 0x96, 0x0F]


@pytest.mark.parametrize("name", having("173"))
def test_register_173(logic_sim, name):
    data = D8[:4]
    ready = {"CLK": 0, "G1": 0, "G2": 0, "CLR": 0, "OE1": 0, "OE2": 0}
    steps = [bits(9, data) | ready, {"CLK": 1}, bits(6, data) | {"CLK": 0, "G2": 1}, {"CLK": 1},
             {"CLK": 0, "G2": 0}, {"CLK": 1}, {"OE1": 1}, {"OE1": 0, "CLR": 1}]
    read = drive(name, steps, **options(name))
    assert [number(read, Q8[:4], i, 5) for i in range(1, 8)] == [9, 9, 9, 9, 6, 0, 0]


@pytest.mark.parametrize("name", having("259"))
def test_latches_with_address(logic_sim, name):
    steps = [{"A": 0, "B": 0, "C": 0, "D": 0, "G": 1, "CLR": 0}, {"CLR": 1}]
    state, expected = 0, [0, 0]
    chance = random.Random(5)
    for _ in range(14):
        address, level = chance.randrange(8), chance.randint(0, 1)
        steps += [bits(address, "ABC") | {"D": level}, {"G": 0}, {"G": 1}]
        new = state & ~(1 << address) | level << address
        expected += [state, new, new]
        state = new
    steps += [bits(6, "ABC") | {"D": 1}, {"CLR": 0, "G": 0}, {"G": 1}]
    expected += [state, 1 << 6, 0]                               # CLR low: only the selected one
    read = drive(name, steps, **options(name))
    assert [number(read, Q8, i, 5) for i in range(len(steps))] == expected


@pytest.mark.parametrize("name", having("237"))
def test_decoder_with_latch(logic_sim, name):
    steps = [bits(n, "ABC") | {"LE": 0, "G1": 1, "G2": 0} for n in range(8)]
    steps += [{"LE": 1}, bits(2, "ABC"), {"G1": 0}, {"G1": 1, "G2": 1}, {"G2": 0, "LE": 0}]
    read = drive(name, steps, **options(name))
    values = [number(read, [f"Y{i}" for i in range(8)], i, 5) for i in range(13)]
    assert values == [1 << n for n in range(8)] + [128, 128, 0, 0, 4]


@pytest.mark.parametrize("name", having("147"))
def test_priority_encoder_147(logic_sim, name):
    pins = [f"D{i}" for i in range(1, 10)]
    chance = random.Random(3)
    values = [0, *(1 << i for i in range(9)), *(chance.randrange(512) for _ in range(14))]
    read = drive(name, [bits(511 - v, pins) for v in values], **options(name))
    assert [15 - number(read, "ABCD", i, 5) for i in range(len(values))] == \
        [v.bit_length() for v in values]


def clocks(count, pin="CLK", first=1):
    """Two steps per clock, it begins with the edge to the level first."""
    return [{pin: first if i % 2 == 0 else 1 - first} for i in range(2 * count)]


@pytest.mark.parametrize("name", having("166") + having("597"))
def test_parallel_in_with_clear(logic_sim, name):
    value = 0b10110010                                           # H is the highest bit
    data = bits(value, "ABCDEFGH")
    if name.endswith("166"):
        steps = [data | {"SER": 1, "LD": 0, "CLK": 0, "INH": 0, "CLR": 1}, {"CLK": 1},
                 {"CLK": 0, "LD": 1}]
    else:
        steps = [data | {"SER": 1, "LD": 1, "CLK": 0, "RCLK": 0, "CLR": 1}, {"RCLK": 1},
                 bits(0, "ABCDEFGH") | {"RCLK": 0, "LD": 0}, {"LD": 1}]
    start = len(steps) - 1
    steps += clocks(10) + [{"CLR": 0}]
    read = drive(name, steps, **options(name))
    seen = [read("QH", start + 2 * i) > middle(name) for i in range(10)]
    assert seen == [bool(value >> 7 - i & 1) for i in range(8)] + [True, True]
    assert read("QH", len(steps) - 1) < 0.5


@pytest.mark.parametrize("name", having("594"))
def test_shift_register_594(logic_sim, name):
    outs = [f"Q{c}" for c in "ABCDEFGH"]
    steps = [{"SER": 0, "SRCLK": 0, "SRCLR": 1, "RCLK": 0, "RCLR": 1}]
    for level in (1, 1, 0, 1, 0, 0, 1, 0):
        steps += [{"SER": level, "SRCLK": 0}, {"SRCLK": 1}]
    steps += [{"RCLK": 1}, {"RCLK": 0, "SRCLR": 0}, {"RCLR": 0}]
    read = drive(name, steps, **options(name))
    high = middle(name) * 2
    last = len(steps) - 1
    assert [read(pin, last - 2) > high / 2 for pin in outs] == [False, True, False, False, True, False,
                                                               True, True]
    assert read("QHS", last - 2) > high / 2 and read("QHS", last - 1) < 0.5
    assert number(read, outs, last - 1, high) and number(read, outs, last, high) == 0


@pytest.mark.parametrize("name", having("390") + having("90"))
def test_decade_counters(logic_sim, name):
    clear = {"CLR": 0} if name.endswith("390") else {"R1": 0, "R2": 1, "S1": 0, "S2": 1}
    now = {"CLR": 1} if name.endswith("390") else {"R1": 1, "R2": 1}
    # a source is at CKB too, so it counts to 2 and to 5 at the same time
    steps = [{"CKA": 1, "CKB": 1} | clear | now, clear]
    for i in range(24):
        steps.append({"CKA": 1 - i % 2 ^ 1, "CKB": 1 - i % 2 ^ 1})
    steps += [now]
    read = drive(name, steps, **options(name))
    high = middle(name) * 2
    for i in range(12):
        slot = 2 + 2 * i
        assert (read("QA", slot) > high / 2) == (i + 1) % 2, i
        assert number(read, Q4[1:], slot, high) == (i + 1) % 5, i
    assert number(read, Q4, len(steps) - 1, high) == 0


@pytest.mark.parametrize("name, size", [(n, 10) for n in having("390") + having("90")]
                         + [(n, 16) for n in having("93")])
def test_counters_with_both_parts(logic_sim, name, size):
    """QA is connected to CKB."""
    pins = library().models[name.lower()].split("params:")[0].split()[2:]
    volts = options(name)["high"]
    idle = {"CLR": "clr", "R1": "clr", "R2": "clr", "S1": "0", "S2": "0", "CKA": "clk", "CKB": "QA"}
    nodes = " ".join(idle.get(pin, pin) for pin in pins)
    result = simulate("\n".join([
        "test", f"X1 {nodes} {name} VCC={volts}", f"Vc clk 0 PULSE(0 {volts} 0 2n 2n 98n 200n)",
        f"Vr clr 0 PWL(0 {volts} 40n {volts} 42n 0)", *(f"R{p} {p} 0 1Meg" for p in Q4),
        library().models_for({name}), f".tran 0 {(size + 5) * 200}n", ".end"]))
    signals = {s.name.lower(): s for s in result.signals}
    values = [sum((np.interp((i * 200 + 90) * 1e-9, signals[f"v({p.lower()})"].t,
                             signals[f"v({p.lower()})"].y) > volts * 0.45) << k
                  for k, p in enumerate(Q4)) for i in range(size + 4)]
    assert values == [i % size for i in range(size + 4)]


def test_ls90_sets_nine(logic_sim):
    idle = {"CKA": 1, "CKB": 1, "R1": 0, "R2": 0}
    read = drive("74LS90", [idle | {"S1": 1, "S2": 1}, {"S2": 0}, {"R1": 1, "R2": 1}, {"S2": 1}])
    assert [number(read, Q4, i, 4) for i in range(4)] == [9, 9, 0, 9]


@pytest.mark.parametrize("name", having("4515"))
def test_decoder_4515(logic_sim, name):
    outs = [f"Y{i}" for i in range(16)]
    steps = [bits(n, "ABCD") | {"LE": 1, "INH": 0} for n in range(16)]
    steps += [{"LE": 0}, bits(3, "ABCD"), {"INH": 1}]
    read = drive(name, steps, **options(name))
    high = options(name)["high"]
    values = [65535 - number(read, outs, i, high) for i in range(19)]
    assert values == [1 << n for n in range(16)] + [1 << 15, 1 << 15, 0]


SEGMENTS = {0: "ABCDEF", 1: "BC", 2: "ABDEG", 3: "ABCDG", 4: "BCFG", 5: "ACDFG", 6: "ACDEFG",
            7: "ABC", 8: "ABCDEFG", 9: "ABCDFG"}


@pytest.mark.parametrize("name", having("4543"))
def test_segments_for_lcds(logic_sim, name):
    steps = [bits(n, "ABCD") | {"LD": 1, "BI": 0, "PH": 0} for n in range(16)]
    steps += [bits(7, "ABCD"), {"LD": 0}, bits(2, "ABCD"), {"PH": 1}, {"BI": 1}, {"PH": 0}]
    read = drive(name, steps, **options(name))
    high = options(name)["high"]

    def lit(slot):
        return "".join(s for s in "ABCDEFG" if read(f"Q{s}", slot) > high / 2)
    assert [lit(n) for n in range(16)] == [SEGMENTS.get(n, "") for n in range(16)]
    assert [lit(n) for n in range(16, 22)] == ["ABC", "ABC", "ABC", "DEFG", "ABCDEFG", ""]


@pytest.mark.parametrize("name", having("107") + ["74HCT73"])
def test_jk_with_clear(logic_sim, name):
    steps = [{"J": 1, "K": 1, "CLK": 1, "CLR": 0}, {"CLR": 1}, *clocks(4, first=0),
             {"K": 0, "J": 0}, *clocks(1, first=0), {"K": 1}, *clocks(1, first=0)]
    read = drive(name, steps, **options(name))
    levels = [read("Q", i) > 2.5 for i in (1, 2, 4, 6, 8, 11, 14)]
    assert levels == [False, True, False, True, False, False, False]
    assert all((read("NQ", i) > 2.5) != (read("Q", i) > 2.5) for i in range(len(steps)))


@pytest.mark.parametrize("name", ["74HC4015", "74HC4094", "74HCT4094"])
def test_shift_registers_of_the_4000_series(logic_sim, name):
    outs = [f"Q{i}" for i in range(1, 5 if name.endswith("15") else 9)]
    idle = {"D": 0, "CLK": 0} | ({"R": 0} if len(outs) == 4 else {"STR": 1, "OE": 1})
    steps, state, expected = [idle | ({"R": 1} if len(outs) == 4 else {})], 0, []
    if len(outs) == 8:                                           # it has no clear
        steps += [s for _ in range(8) for s in clocks(1)]
    else:
        steps += [{"R": 0}]
    first = len(steps)
    for level in (1, 0, 1, 1, 0, 0, 0, 1, 1):
        steps += [{"D": level, "CLK": 0}, {"CLK": 1}]
        state = (state << 1 | level) % (1 << len(outs))
        expected.append(state)
    if len(outs) == 8:
        steps += [{"STR": 0, "D": 0, "CLK": 0}, {"CLK": 1}, {"OE": 0}]
    read = drive(name, steps, **options(name))
    assert [number(read, outs, first + 1 + 2 * i, 5) for i in range(9)] == expected
    if len(outs) == 8:
        assert number(read, outs, len(steps) - 2, 5) == state
        assert number(read, outs, len(steps) - 1, 5) == 0


@pytest.mark.parametrize("name", ["74HC4020", "74HCT4020", "74HCT4024"])
def test_long_ripple_counters(logic_sim, name):
    outs = [1, 4, 5, 6, 7] if name.endswith("20") else range(1, 8)
    steps = [{"CLK": 1, "CLR": 1}, {"CLR": 0}, *clocks(100, first=0)]
    read = drive(name, steps, **options(name))
    for count in (1, 7, 8, 31, 32, 63, 64, 99):
        assert [read(f"Q{i}", 2 * count) > 2.5 for i in outs] == \
            [bool(count >> i - 1 & 1) for i in outs], count


@pytest.mark.parametrize("name", having("4520"))
def test_counter_4520(logic_sim, name):
    high = options(name)["high"]
    steps = [{"CLK": 0, "EN": 1, "R": 1}, {"R": 0}, *clocks(18), {"EN": 0}, *clocks(2)]
    read = drive(name, steps, **options(name))
    assert [number(read, Q4, 2 + 2 * i, high) for i in range(18)] == [(i + 1) % 16 for i in range(18)]
    assert number(read, Q4, len(steps) - 1, high) == 2


@pytest.mark.parametrize("name", ["74HC4067", "74HCT4067"])
def test_analog_multiplexer_4067(logic_sim, name):
    steps = [bits(n, "ABCD") | {"INH": 0} for n in range(16)] + [{"INH": 1}]
    text = "\n".join(f"V{i} s{i} 0 {0.3 * i}\nRs{i} s{i} X{i} 1" for i in range(16))
    read = drive(name, steps, load="1G", extra=text + "\nRl X 0 100k")
    assert [read("X", i) for i in range(17)] == \
        pytest.approx([0.3 * i for i in range(16)] + [0], abs=0.02)


SWITCHES = [("74LV4051", {"A": 1, "B": 1, "C": 0, "INH": 0}, "X3", "X"),
            ("74LV4052", {"A": 0, "B": 1, "INH": 0}, "Y2", "Y"),
            ("74LV4053", {"A": 1, "INH": 0}, "X1", "X"), ("74LV4066", {"C": 1}, "A", "B")]


@pytest.mark.parametrize("part, inputs, a, b", SWITCHES)
def test_low_voltage_switches(logic_sim, part, inputs, a, b):
    ohms = 23
    ground = "" if part.endswith("66") else "\nRee VEE 0 1"
    read = drive(part, [inputs], load="1G", extra=f"Vs s 0 2\nRs s {a} 1\nRl {b} 0 100{ground}")
    current = read(b, 0) / 100
    assert (read(a, 0) - read(b, 0)) / current == pytest.approx(ohms, rel=0.05)


def pulse(name, trigger, stop, ohms="10k", farads="300p"):
    volts = options(name)["high"]
    read = drive(name, trigger, **options(name),
                 extra=f"Rt vr RC {ohms}\nVr vr 0 {volts}\nCt RC 0 {farads}")
    q = read.signals["v(q)"]
    high = (q.y > middle(name)).astype(float)
    return np.trapezoid(high, q.t), read


@pytest.mark.parametrize("name", having("221") + having("423") + ["74LV123"])
def test_one_shots(logic_sim, name):
    factor = 1 if name.startswith("74LV") else 0.7 if name.endswith("221") else 0.45
    idle = {"A": 0, "B": 0, "CLR": 1}
    length = factor * 3e-6
    slots = int(length / 200e-9 * 2.2) + 6
    once, _ = pulse(name, [idle, {"B": 1}, *[{"B": 0}] * slots], slots)
    assert once == pytest.approx(length, rel=0.12)
    # a second trigger after half of the pulse: only the 221 does not care
    half = int(length / 400e-9)
    twice, _ = pulse(name, [idle, {"B": 1}, *[{"B": 0}] * half, {"B": 1}, *[{"B": 0}] * slots], slots)
    more = 0 if name.endswith("221") else (half + 1) * 200e-9
    assert twice == pytest.approx(length + more, rel=0.12)
    # CLR ends the pulse at once. When it rises, all but the 423 start a new one
    short, read = pulse(name, [idle, {"B": 1}, {"CLR": 0}, {"CLR": 1}, *[{}] * slots], slots)
    assert read("Q", 2) < 0.5
    assert (read("Q", 3) > middle(name)) == (not name.endswith("423"))
    assert short == pytest.approx(200e-9 + (0 if name.endswith("423") else length), rel=0.2)


@pytest.mark.parametrize("name", ["74LVC1G80", "74LVC1G332", "74LVC2G17", "74LVC2G34", "74LVC3G04",
                                  "74LVC3G17", "74LVC3G34", "74LVC2G157"])
def test_small_packages(logic_sim, name):
    if name.endswith("80"):
        steps = [{"D": 1, "CLK": 0}, {"CLK": 1}, {"D": 0}, {"CLK": 0}, {"CLK": 1}]
        expected = [None, 0, 0, 0, 1]
    elif name.endswith("332"):
        steps = [bits(i, "ABC") for i in range(8)]
        expected = [int(i > 0) for i in range(8)]
    elif name.endswith("157"):
        steps = [bits(i, ("A", "B", "S")) | {"G": 0} for i in range(8)]
        expected = [s["B"] if s["S"] else s["A"] for s in steps]
    else:
        steps = [{"A": 0}, {"A": 1}, {"A": 0}]
        expected = [1, 0, 1] if name.endswith("04") else [0, 1, 0]
    out = "NQ" if name.endswith("80") else "Y"
    read = drive(name, steps, **options(name))
    assert [read(out, i) for i, v in enumerate(expected) if v is not None] == \
        pytest.approx([3.3 * v for v in expected if v is not None], abs=0.02)


def test_lv_in_the_catalogue():
    parts = [p for p in library().parts.values() if p.category == "74LV logic"]
    assert len(parts) == 45 and all(p.id.startswith("74LV") for p in parts)
