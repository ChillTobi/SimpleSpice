"""The 74HC and 74HCT parts against their truth tables, levels and delays."""

import importlib.util
from pathlib import Path

import numpy as np
import pytest

from simplespice.library import library
from simplespice.simulate import simulate

SLOT = 200          # ns for each step of a test


def generator():
    path = Path(__file__).parents[1] / "tools/make_logic.py"
    spec = importlib.util.spec_from_file_location("make_logic", path)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def drive(name, steps, high=5.0, params="", load="10Meg", extra="", slot=SLOT):
    """Simulate a part. steps: one {input: level} per time slot. Returns read(pin, slot)."""
    pins = library().models[name.lower()].split("params:")[0].split()[2:]
    inputs = sorted({pin for step in steps for pin in step})
    lines, now = [], {}
    for pin in inputs:
        points, value = [], 0
        for i, step in enumerate(steps):
            new = step.get(pin, now.get(pin, 0))
            start = i * slot
            points += [f"{start}n {value * high}", f"{start + 2}n {new * high}"] if i else \
                [f"0 {new * high}"]
            value = now[pin] = new
        lines.append(f"V{pin} {pin} 0 PWL({' '.join(points)})")
    lines += [f"R{pin} {pin} 0 {load}" for pin in pins if pin not in inputs]
    text = "\n".join(["test", *lines, f"X1 {' '.join(pins)} {name} {params}", extra,
                      library().models_for({name}), f".tran 0 {len(steps) * slot}n", ".end"])
    result = simulate(text)
    signals = {s.name.lower(): s for s in result.signals}

    def read(pin, number):
        s = signals[f"v({pin.lower()})"]
        return float(np.interp((number + 0.95) * slot * 1e-9, s.t, s.y))
    read.signals = signals
    return read


def bits(value, pins):
    return {pin: value >> i & 1 for i, pin in enumerate(pins)}


def check(name, steps, expected, high=5.0, margin=0.01, **options):
    """expected: one {output: level} per step."""
    read = drive(name, steps, high, **options)
    for slot, outputs in enumerate(expected):
        found = {pin: read(pin, slot) for pin in outputs}
        assert found == pytest.approx({p: v * high for p, v in outputs.items()}, abs=margin), \
            (slot, steps[slot])


GATES = {
    "00": lambda *x: not all(x), "02": lambda *x: not any(x), "04": lambda a: not a,
    "08": lambda *x: all(x), "10": lambda *x: not all(x), "11": lambda *x: all(x),
    "14": lambda a: not a, "27": lambda *x: not any(x), "32": lambda *x: any(x),
    "86": lambda a, b: a != b, "132": lambda *x: not all(x),
}
both = pytest.mark.parametrize("series", ["74HC", "74HCT"])


def test_library_file_is_up_to_date():
    for path, text in generator().libraries().items():
        assert path.read_text(encoding="utf-8") == text


def test_every_part_is_in_the_catalogue():
    names = {n.upper() for n in library().models if n.startswith("74hc")}
    parts = {p.value for p in library().parts.values() if p.value.startswith("74HC")}
    assert parts == names and len(names) == 212


@both
@pytest.mark.parametrize("part", GATES)
def test_gates(logic_sim, series, part):
    pins = "ABC"[:GATES[part].__code__.co_argcount or
                 (3 if part in ("10", "11", "27") else 2)]
    steps = [bits(n, pins) for n in range(1 << len(pins))]
    check(series + part, steps, [{"Y": int(GATES[part](*s.values()))} for s in steps])


@both
@pytest.mark.parametrize("part", ["125", "126", "244"])
def test_tristate(logic_sim, series, part):
    on = int(part == "126")
    steps = [{"A": a, "OE": oe} for oe in (on, 1 - on) for a in (0, 1)]
    # switched off, two resistors hold the output at a third
    read = drive(series + part, steps, load="10k", extra="Vp p 0 5\nRp p Y 20k")
    assert [read("Y", i) for i in range(4)] == pytest.approx([0, 5, 5 / 3, 5 / 3], abs=0.05)


@both
def test_d_flipflop(logic_sim, series):
    idle = {"PRE": 1, "CLR": 1, "CLK": 0}
    steps = [idle | {"CLR": 0, "D": 1}, idle, {"CLK": 1}, {"D": 0}, {"CLK": 0}, {"CLK": 1},
             {"PRE": 0}, {"PRE": 1}, {"CLR": 0}, {"PRE": 0}]
    q = [0, 0, 1, 1, 1, 0, 1, 1, 0, 1]
    nq = [1, 1, 0, 0, 0, 1, 0, 0, 1, 1]
    check(series + "74", steps, [{"Q": a, "NQ": b} for a, b in zip(q, nq)])


@both
def test_jk_flipflop(logic_sim, series):
    steps = [{"PRE": 1, "CLR": 0, "CLK": 1, "J": 1, "K": 0}, {"CLR": 1}, {"CLK": 0}, {"CLK": 1},
             {"K": 1, "J": 1}, {"CLK": 0}, {"CLK": 1}, {"CLK": 0}, {"CLK": 1, "J": 0, "K": 0},
             {"CLK": 0}, {"CLK": 1, "K": 1}, {"CLK": 0}]
    q = [0, 0, 1, 1, 1, 0, 0, 1, 1, 1, 1, 0]
    check(series + "112", steps, [{"Q": a, "NQ": 1 - a} for a in q])


def clocked(values, clock, first):
    """Steps that set the inputs while the clock is low, then clock."""
    steps = [first]
    for value in values:
        steps += [value | {clock: 0}, {clock: 1}]
    return steps


@both
def test_shift_register_164(logic_sim, series):
    data = [1, 0, 1, 1, 0, 0, 1, 0, 1]
    steps = clocked([{"A": d, "B": 1} for d in data], "CLK", {"CLR": 0, "CLK": 0})
    steps[1]["CLR"] = 1
    state, expected = [0] * 8, [dict.fromkeys(["QA", "QH"], 0)]
    for d in data:
        expected.append({f"Q{c}": s for c, s in zip("ABCDEFGH", state)})
        state = [d, *state[:-1]]
        expected.append({f"Q{c}": s for c, s in zip("ABCDEFGH", state)})
    check(series + "164", steps + [{"CLR": 0}],
          expected + [{f"Q{c}": 0 for c in "ABCDEFGH"}])


@both
def test_shift_register_165(logic_sim, series):
    word = 0b10110010           # H is the first to come out
    loaded = [word >> i & 1 for i in range(8)]
    steps = [bits(word, "ABCDEFGH") | {"LD": 0, "CLK": 0, "INH": 0, "SER": 1}, {"LD": 1}]
    expected = [{"QH": loaded[7]}, {"QH": loaded[7]}]
    for i in range(8):
        steps += [{"CLK": 1}, {"CLK": 0}]
        out = ([1] * (i + 1) + loaded)[7]
        expected += [{"QH": out, "NQH": 1 - out}] * 2
    check(series + "165", steps, expected)


@both
def test_shift_register_595(logic_sim, series):
    data = [1, 1, 0, 1, 0, 0, 1, 0]
    steps = clocked([{"SER": d} for d in data], "SRCLK",
                    {"SRCLR": 1, "RCLK": 0, "OE": 0, "SRCLK": 0})
    outs = [f"Q{c}" for c in "ABCDEFGH"]
    expected = [dict.fromkeys(outs, 0)] * len(steps)
    steps += [{"RCLK": 1}, {"SRCLR": 0}]
    held = dict(zip(outs, reversed(data)))
    check(series + "595", steps, expected + [held | {"QHS": 1}, held | {"QHS": 0}])


@both
@pytest.mark.parametrize("part, inputs, select", [
    ("151", [f"D{i}" for i in range(8)], "ABC"), ("153", [f"D{i}" for i in range(4)], "AB"),
    ("157", ["A", "B"], "S")])
def test_multiplexers(logic_sim, series, part, inputs, select):
    steps, expected = [], []
    for n in range(len(inputs)):
        for word in (1 << n, ~(1 << n)):
            steps.append(bits(word, inputs) | bits(n, select) | {"G": 0})
            expected.append({"Y": int(word == 1 << n)})
    steps.append(bits(-1, inputs) | {"G": 1})
    expected.append({"Y": 0})
    if part == "151":
        expected = [e | {"W": 1 - e["Y"]} for e in expected]
    check(series + part, steps, expected)


@both
def test_decoder_138(logic_sim, series):
    on = {"G1": 1, "G2A": 0, "G2B": 0}
    outs = [f"Y{i}" for i in range(8)]
    steps = [bits(n, "ABC") | on for n in range(8)]
    expected = [bits(~(1 << n), outs) for n in range(8)]
    for wrong in ({"G1": 0}, {"G2A": 1}, {"G2B": 1}):
        steps.append(on | wrong)
        expected.append(bits(-1, outs))
    check(series + "138", steps, expected)


@both
def test_decoder_238(logic_sim, series):
    outs = [f"Y{i}" for i in range(8)]
    steps = [bits(n, "ABC") | {"G1": 1, "G2A": 0, "G2B": 0} for n in range(8)] + [{"G2B": 1}]
    check(series + "238", steps, [bits(1 << n, outs) for n in range(8)] + [bits(0, outs)])


Q4 = ["QA", "QB", "QC", "QD"]


@both
@pytest.mark.parametrize("part", ["161", "163"])
def test_counters(logic_sim, series, part):
    steps = [{"CLK": 0, "CLR": 0, "LD": 1, "ENP": 1, "ENT": 1}, {"CLK": 1}, {"CLK": 0, "CLR": 1}]
    count, expected = 0, [None, 0, 0]
    for _ in range(17):
        count = (count + 1) % 16
        steps += [{"CLK": 1}, {"CLK": 0}]
        expected += [count, count]
    steps += [{"LD": 0} | bits(13, "ABCD"), {"CLK": 1}, {"CLK": 0, "LD": 1, "ENP": 0}, {"CLK": 1},
              {"CLK": 0, "ENP": 1}, {"CLK": 1}, {"CLK": 0}, {"CLK": 1}, {"CLK": 0, "ENT": 0},
              {"CLR": 0}, {"CLK": 1}]
    expected += [1, 13, 13, 13, 13, 14, 14, 15, 15, 0 if part == "161" else 15, 0]
    gated = len(steps) - 3
    expected = [{} if n is None else bits(n, Q4) | {"RCO": int(n == 15 and i < gated)}
                for i, n in enumerate(expected)]
    check(series + part, steps, expected)


@both
@pytest.mark.parametrize("part, outs", [("393", Q4), ("4040", [f"Q{c}" for c in "ABCDEFGHIJKL"])])
def test_ripple_counters(logic_sim, series, part, outs):
    steps, expected = [{"CLK": 0, "CLR": 1}, {"CLR": 0}], [bits(0, outs)] * 2
    for n in range(18):
        steps += [{"CLK": 1}, {"CLK": 0}]
        expected += [bits(n, outs), bits(n + 1, outs)]
    check(series + part, steps + [{"CLR": 1}], expected + [bits(0, outs)])


def test_decade_counter(logic_sim):
    outs = [f"Q{i}" for i in range(10)]
    steps = [{"CLK": 0, "CLR": 1, "INH": 0}, {"CLR": 0}]
    expected = [bits(1, outs) | {"CO": 1}] * 2
    for n in range(1, 12):
        steps += [{"CLK": 1}, {"CLK": 0}]
        expected += [bits(1 << n % 10, outs) | {"CO": int(n % 10 < 5)}] * 2
    steps += [{"INH": 1}, {"CLK": 1}]
    check("74HC4017", steps, expected + [bits(2, outs)] * 2)


@both
def test_adder(logic_sim, series):
    numbers = [(0, 0, 0), (1, 1, 0), (5, 10, 0), (5, 10, 1), (15, 15, 1), (9, 6, 0), (7, 9, 0),
               (3, 4, 1)]
    a, b, s = ([f"{c}{i}" for i in range(1, 5)] for c in "ABS")
    check(series + "283", [bits(x, a) | bits(y, b) | {"CI": c} for x, y, c in numbers],
          [bits(x + y + c, [*s, "CO"]) for x, y, c in numbers])


@both
def test_decoder_139(logic_sim, series):
    outs = [f"Y{i}" for i in range(4)]
    check(series + "139", [bits(n, "AB") | {"G": n >> 2} for n in range(5)],
          [bits(~(1 << n) if n < 4 else -1, outs) for n in range(5)])


@both
def test_analog_multiplexer(logic_sim, series):
    steps = [bits(n, "ABC") | {"INH": n >> 3, "VEE": 0} for n in range(9)]
    extra = "\n".join(f"Vx{i} s{i} 0 {0.5 * i + 0.5}\nRsrc{i} s{i} X{i} 1" for i in range(8))
    read = drive(series + "4051", steps, load="100k", extra=extra)
    assert [read("X", i) for i in range(9)] == pytest.approx(
        [0.5 * i + 0.5 for i in range(8)] + [0], abs=0.01)


def edge(signal, level, after):
    t, y = signal.t, signal.y - level
    k = np.flatnonzero((y[:-1] * y[1:] <= 0) & (t[1:] > after) & (y[:-1] != y[1:]))[0]
    return t[k] - y[k] * (t[k + 1] - t[k]) / (y[k + 1] - y[k])


@both
def test_delays(logic_sim, series):
    """At 4.5 V and 50 pF, against the datasheet's typical values."""
    hct = series == "74HCT"
    level = 1.3 if hct else 2.25
    delays = generator().DELAYS
    cases = {"00": ("A", {"B": 1}, "Y", 0), "04": ("A", {}, "Y", 0), "08": ("A", {"B": 1}, "Y", 0),
             "86": ("A", {"B": 1}, "Y", 0), "74": ("CLK", {"D": 1, "PRE": 1, "CLR": 1}, "Q", 0),
             "164": ("CLK", {"A": 1, "B": 1, "CLR": 1}, "QA", 0), "138": ("A", {"G1": 1}, "Y0", 0),
             "157": ("S", {"B": 1}, "Y", 0), "595": ("SRCLR", {}, "QHS", None)}
    for part, (pin, fixed, out, which) in cases.items():
        if which is None:
            continue
        typical = delays[part][hct]
        typical = typical[which] if isinstance(typical, tuple) else typical
        high = 3 if hct else 4.5
        read = drive(series + part, [{pin: 0} | {k: v for k, v in fixed.items()}, {pin: 1}], high,
                     "VCC=4.5", extra=f"Cl {out} 0 50p")
        start = edge(read.signals[f"v({pin.lower()})"], level, SLOT * 0.9e-9)
        found = edge(read.signals[f"v({out.lower()})"], level, SLOT * 1e-9) - start
        assert found * 1e9 == pytest.approx(typical, abs=1.6), part


def test_the_supply_sets_levels_and_speed(logic_sim):
    def run(vcc):
        s = drive("74HC04", [{"A": 0}, {"A": 1}], vcc, f"VCC={vcc}").signals["v(y)"]
        return s.y.max(), edge(s, vcc / 2, SLOT * 1e-9) - SLOT * 1e-9
    (high2, slow), (high6, fast) = run(2), run(6)
    assert (high2, high6) == pytest.approx((2, 6), abs=0.01) and slow > 4 * fast


@pytest.mark.parametrize("name, sees_high", [("74HC04", False), ("74HCT04", True)])
def test_33_volts_into_5_volts(logic_sim, name, sees_high):
    """The reason to use 74HCT: it reads 2.4 V as high, 74HC does not."""
    read = drive(name, [{"A": 1}], 2.4)
    assert read("Y", 0) == pytest.approx(0 if sees_high else 5, abs=0.01)


def test_output_resistance(logic_sim):
    """About 0.2 V at 4 mA and 4.5 V."""
    read = drive("74HC00", [{"A": 1, "B": 1}], 4.5, "VCC=4.5", extra="I1 0 Y 4m")
    assert 0.1 < read("Y", 0) < 0.26


@pytest.mark.parametrize("name, up, down", [("74HC14", 2.5, 1.6), ("74HCT14", 1.55, 0.85)])
def test_schmitt_thresholds(logic_sim, name, up, down):
    result = simulate(f"t\nV1 a 0 PWL(0 0 100u 4.5 200u 0)\nX1 a y {name} VCC=4.5\n"
                      f"{library().models_for({name})}\n.tran 200u\n.end")
    y = next(s for s in result.signals if s.name == "V(y)")
    assert edge(y, 2, 1e-6) * 4.5e4 == pytest.approx(up, abs=0.02)
    assert (200e-6 - edge(y, 2, 100e-6)) * 4.5e4 == pytest.approx(down, abs=0.02)


DATA8 = [f"D{i}" for i in range(8)]
OUT8 = [f"Q{i}" for i in range(8)]


@both
def test_register_with_clear(logic_sim, series):
    steps = [{**bits(0xA5, DATA8), "CLR": 1, "CLK": 0}, {"CLK": 1}, bits(0x3C, DATA8), {"CLK": 0},
             {"CLK": 1}, {"CLR": 0}]
    check(f"{series}273", steps, [{}, *(bits(v, OUT8) for v in (0xA5, 0xA5, 0xA5, 0x3C, 0))])


@both
@pytest.mark.parametrize("number", ["374", "574"])
def test_register_with_enable(logic_sim, series, number):
    steps = [{**bits(0xA5, DATA8), "OE": 0, "CLK": 0}, {"CLK": 1}, bits(0x3C, DATA8), {"OE": 1},
             {"CLK": 0}, {"CLK": 1}, {"OE": 0}]
    off = bits(0, OUT8)                                     # the load pulls it down
    check(f"{series}{number}", steps, [{}, bits(0xA5, OUT8), bits(0xA5, OUT8), off, off, off,
                                       bits(0x3C, OUT8)], margin=0.06, load="10k", slot=400)


@both
@pytest.mark.parametrize("number", ["373", "573"])
def test_latch(logic_sim, series, number):
    steps = [{**bits(0xA5, DATA8), "OE": 0, "LE": 1}, bits(0x3C, DATA8), {"LE": 0},
             bits(0xFF, DATA8), {"OE": 1}]
    check(f"{series}{number}", steps, [bits(v, OUT8) for v in (0xA5, 0x3C, 0x3C, 0x3C, 0)],
          margin=0.06, load="10k", slot=400)


@both
def test_buffers_of_eight(logic_sim, series):
    a, b, y = ([f"{c}{i}" for i in range(8)] for c in "ABY")
    steps = [{**bits(0xA5, a), "OE1": 0, "OE2": 0}, bits(0x3C, a), {"OE1": 1},
             {"OE1": 0, "OE2": 1}]
    check(f"{series}541", steps, [bits(v, y) for v in (0xA5, 0x3C, 0, 0)],
          margin=0.06, load="10k", slot=400)
    check(f"{series}245", [{**bits(0xA5, a), "DIR": 1, "OE": 0}, bits(0x3C, a), {"OE": 1}],
          [bits(v, b) for v in (0xA5, 0x3C, 0)], margin=0.06, load="10k", slot=400)
    check(f"{series}245", [{**bits(0xA5, b), "DIR": 0, "OE": 0}, bits(0x3C, b), {"OE": 1}],
          [bits(v, a) for v in (0xA5, 0x3C, 0)], margin=0.06, load="10k", slot=400)


@both
def test_comparator_of_numbers(logic_sim, series):
    a, b = (["A0", "A1", "A2", "A3"], ["B0", "B1", "B2", "B3"])
    pairs = [(5, 9), (9, 5), (12, 12), (7, 8), (8, 7), (0, 15)]
    steps = [{**bits(x, a), **bits(y, b), "LTI": 0, "EQI": 1, "GTI": 0} for x, y in pairs]
    steps.append({**bits(3, a), **bits(3, b), "EQI": 0, "GTI": 1})      # a lower stage decides
    wanted = [{"LT": x < y, "EQ": x == y, "GT": x > y} for x, y in pairs]
    check(f"{series}85", steps, [*wanted, {"LT": 0, "EQ": 0, "GT": 1}])


@both
def test_one_of_ten(logic_sim, series):
    y = [f"Y{i}" for i in range(10)]
    check(f"{series}42", [bits(n, "ABCD") for n in range(16)],
          [{pin: i != n for i, pin in enumerate(y)} for n in range(16)])


@both
@pytest.mark.parametrize("number", ["4052", "4053", "4060", "4066", "4511"])
def test_parts_shared_with_cd4000_have_the_same_pins(series, number):
    def pins(name):
        return library().models[name.lower()].split("params:")[0].split()[2:]
    assert pins(f"{series}{number}") == pins(f"CD{number}")
