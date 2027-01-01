"""The CD4000 parts against their truth tables, levels and delays."""

import numpy as np
import pytest
from test_74hc import GATES, bits, check, clocked, drive, edge, generator

from simplespice.library import library
from simplespice.simulate import simulate

FAST = {"high": 15.0, "params": "VCC=15", "slot": 600}
TABLES = {"4001": "02", "4011": "00", "4071": "32", "4081": "08", "4070": "86", "4093": "132",
          "4023": "10", "4025": "27", "4073": "11", "4069": "04", "4049": "04", "40106": "14"}


def test_every_part_is_in_the_catalogue():
    names = {n.upper() for n in library().models if n.startswith("cd4")}
    parts = {p.value for p in library().parts.values() if p.category == "CD4000 logic"}
    assert parts == names and len(names) == 87


@pytest.mark.parametrize("part", [*TABLES, "4050"])
def test_gates(logic_sim, part):
    rule = GATES[TABLES[part]] if part in TABLES else bool
    count = len(library().models[f"cd{part}"].split("params:")[0].split()) - 3
    steps = [bits(n, "ABC"[:count]) for n in range(1 << count)]
    check(f"CD{part}", steps, [{"Y": int(rule(*s.values()))} for s in steps], **FAST)


def test_d_flipflop(logic_sim):
    steps = [{"S": 0, "R": 1, "CLK": 0, "D": 1}, {"R": 0}, {"CLK": 1}, {"D": 0}, {"CLK": 0},
             {"CLK": 1}, {"S": 1}, {"S": 0}, {"R": 1}, {"S": 1}]
    q, nq = [0, 0, 1, 1, 1, 0, 1, 1, 0, 1], [1, 1, 0, 0, 0, 1, 0, 0, 1, 1]
    check("CD4013", steps, [{"Q": a, "NQ": b} for a, b in zip(q, nq)], **FAST)


def test_jk_flipflop(logic_sim):
    steps = [{"S": 0, "R": 1, "CLK": 0, "J": 1, "K": 0}, {"R": 0}, {"CLK": 1}, {"CLK": 0},
             {"K": 1}, {"CLK": 1}, {"CLK": 0}, {"CLK": 1}, {"CLK": 0, "J": 0, "K": 0}, {"CLK": 1},
             {"CLK": 0, "K": 1}, {"CLK": 1}]
    q = [0, 0, 1, 1, 1, 0, 0, 1, 1, 1, 1, 0]
    check("CD4027", steps, [{"Q": a, "NQ": 1 - a} for a in q], **FAST)


def test_shift_register_4015(logic_sim):
    data = [1, 0, 1, 1, 0]
    steps = clocked([{"D": d} for d in data], "CLK", {"R": 1, "CLK": 0})
    steps[1]["R"] = 0
    outs, state, expected = ["Q1", "Q2", "Q3", "Q4"], [0] * 4, [{"Q1": 0}]
    for d in data:
        expected.append(dict(zip(outs, state)))
        state = [d, *state[:-1]]
        expected.append(dict(zip(outs, state)))
    check("CD4015", steps, expected, **FAST)


def test_shift_register_4094(logic_sim):
    data = [1, 1, 0, 1, 0, 0, 1, 0]
    outs = [f"Q{i}" for i in range(1, 9)]
    steps = clocked([{"D": d} for d in data], "CLK", {"STR": 1, "OE": 1, "CLK": 0, "D": 0})
    held = dict(zip(outs, reversed(data)))
    expected = [None] * (len(steps) - 1) + [held | {"QS": 1}]
    steps += [{"STR": 0}, {"CLK": 0, "D": 1}, {"CLK": 1}, {"STR": 1}]
    expected += [held, held, held, dict(zip(outs, [1, *reversed(data)]))]
    check("CD4094", steps, [e or {} for e in expected], **FAST)


def test_the_4094_switches_its_outputs_off(logic_sim):
    steps = [{"STR": 1, "OE": 1, "CLK": 0, "D": 1}, {"CLK": 1}, {"OE": 0}]
    read = drive("CD4094", steps, load="100k", extra="Rp Q1 0 100k", **FAST)
    assert [read("Q1", 1), read("Q1", 2)] == pytest.approx([15, 0], abs=0.1)


def test_counter_4017(logic_sim):
    outs = [f"Q{i}" for i in range(10)]
    steps, expected = [{"CLK": 0, "CLR": 1, "INH": 0}, {"CLR": 0}], [bits(1, outs) | {"CO": 1}] * 2
    for n in range(1, 12):
        steps += [{"CLK": 1}, {"CLK": 0}]
        expected += [bits(1 << n % 10, outs) | {"CO": int(n % 10 < 5)}] * 2
    check("CD4017", steps, expected, **FAST)


@pytest.mark.parametrize("part, size", [("4518", 10), ("4520", 16)])
def test_dual_counters(logic_sim, part, size):
    outs = ["QA", "QB", "QC", "QD"]
    steps, expected = [{"CLK": 0, "R": 1, "EN": 1}, {"R": 0}], [bits(0, outs)] * 2
    for n in range(1, 19):
        steps += [{"CLK": 1}, {"CLK": 0}]
        expected += [bits(n % size, outs)] * 2
    steps += [{"EN": 0}, {"CLK": 1}, {"EN": 1}, {"R": 1}]       # EN is a second clock input
    last = 18 % size
    expected += [bits(last, outs), bits(last, outs), bits(last + 1, outs), bits(0, outs)]
    check(f"CD{part}", steps, expected, **FAST)


@pytest.mark.parametrize("part, outs", [
    ("4040", {i: f"Q{'ABCDEFGHIJKL'[i]}" for i in range(6)}),
    ("4020", {0: "Q1", 3: "Q4", 4: "Q5", 5: "Q6"}), ("4060", {3: "Q4", 4: "Q5", 5: "Q6"})])
def test_ripple_counters(logic_sim, part, outs):
    clock, clear = ("RS", "R") if part == "4060" else ("CLK", "CLR")
    steps, counts = [{clock: 0, clear: 1}, {clear: 0}], [0, 0]
    for n in range(40):
        steps += [{clock: 1}, {clock: 0}]
        counts += [n, n + 1]
    check(f"CD{part}", steps + [{clear: 1}],
          [{pin: n >> i & 1 for i, pin in outs.items()} for n in [*counts, 0]], **FAST)


def test_4060_as_an_rc_oscillator(logic_sim):
    """The datasheet: about 1 / (2.2 R C)."""
    result = simulate("t\nX1 rs rtc ctc 0 q4 q5 q6 q7 q8 q9 q10 q12 q13 q14 CD4060 VCC=10\n"
                      f"Rs rs n 100k\nRt rtc n 10k\nCt ctc n 1n\n{library().models_for({'CD4060'})}\n"
                      ".tran 1m\n.end")
    q4 = next(s for s in result.signals if s.name == "V(q4)")
    one = edge(q4, 5, 1e-6)
    period = 2 * (edge(q4, 5, one + 1e-6) - one)
    assert period / 16 == pytest.approx(2.2 * 10e3 * 1e-9, rel=0.1)


def test_decoder_4028(logic_sim):
    outs = [f"Y{i}" for i in range(10)]
    check("CD4028", [bits(n, "ABCD") for n in range(16)],
          [bits(1 << n if n < 10 else 0, outs) for n in range(16)], **FAST)


def test_segments_4511(logic_sim):
    shown = ["ABCDEF", "BC", "ABDEG", "ABCDG", "BCFG", "ACDFG", "CDEFG", "ABC", "ABCDEFG",
             "ABCFG", "", ""]
    steps = [bits(n, "ABCD") | {"LE": 0, "BL": 1, "LT": 1} for n in range(12)]
    steps += [bits(3, "ABCD"), {"LE": 1}, bits(8, "ABCD"), {"BL": 0}, {"LT": 0}]
    shown += [shown[3]] * 3 + ["", "ABCDEFG"]
    check("CD4511", steps, [{f"Q{c}": int(c in text) for c in "ABCDEFG"} for text in shown], **FAST)


def test_analog_switches(logic_sim):
    sources = "\n".join(f"Vx{i} {side}{i} 0 {volts}" for i, side, volts in
                        [(0, "X", 1), (1, "X", 2), (2, "X", 3), (3, "X", 4)])
    steps = [bits(n, "AB") | {"INH": n >> 2, "VEE": 0} for n in range(5)]
    read = drive("CD4052", steps, 10, "VCC=10", load="100k", slot=600,
                 extra=sources.replace("Vx", "Vs") + "\nVy Y3 0 7")
    assert [read("X", i) for i in range(5)] == pytest.approx([1, 2, 3, 4, 0], abs=0.03)
    assert read("Y", 3) == pytest.approx(7, abs=0.05)

    read = drive("CD4053", [{"A": 0, "INH": 0, "VEE": 0}, {"A": 1}, {"INH": 1}], 10, "VCC=10",
                 load="100k", slot=600, extra="V0 X0 0 2\nV1 X1 0 6")
    assert [read("X", i) for i in range(3)] == pytest.approx([2, 6, 0], abs=0.03)

    # 180 ohms at 10 V: the datasheet
    read = drive("CD4066", [{"C": 0}, {"C": 1}], 10, "VCC=10", slot=600, extra="V1 A 0 5\nR1 B 0 1k")
    assert read("B", 0) == pytest.approx(0, abs=0.01)
    assert 5 / read("B", 1) * 1000 - 1000 == pytest.approx(180, rel=0.25)


@pytest.mark.parametrize("vcc", [5, 10])
def test_delays(logic_sim, vcc):
    """At 50 pF. The datasheets have about half the delay at 10 V."""
    delays = generator().CD_DELAYS
    cases = {"4011": ("A", {"B": 1}, "Y"), "4069": ("A", {}, "Y"), "4050": ("A", {}, "Y"),
             "4013": ("CLK", {"D": 1, "S": 0, "R": 0}, "Q"),
             "4094": ("CLK", {"D": 1, "STR": 1, "OE": 1}, "Q1"),
             "4028": ("A", {}, "Y1"), "4040": ("CLK", {}, "QA")}
    for part, (pin, fixed, out) in cases.items():
        typical = delays[part] if isinstance(delays[part], int) else delays[part][0]
        steps = [{pin: 0} | fixed, {pin: 1}, {pin: 0}]
        read = drive(f"CD{part}", steps, vcc, f"VCC={vcc}", extra=f"Cl {out} 0 50p", slot=1500)
        after = (2 if part == "4040" else 1) * 1500e-9
        found = edge(read.signals[f"v({out.lower()})"], vcc / 2, after) - after - 1e-9
        assert found * 1e9 == pytest.approx(typical * 5 / vcc, rel=0.06, abs=3), part


def test_transition_time(logic_sim):
    """10 to 90 % in 100 ns at 5 V and 50 pF, for a usual gate."""
    y = drive("CD4001", [{"A": 1, "B": 0}, {"A": 0}], slot=600,
              extra="Cl Y 0 50p").signals["v(y)"]
    assert edge(y, 4.5, 600e-9) - edge(y, 0.5, 600e-9) == pytest.approx(100e-9, rel=0.12)


def test_schmitt_thresholds(logic_sim):
    """5.9 and 3.9 V at 10 V."""
    result = simulate("t\nV1 a 0 PWL(0 0 100u 10 200u 0)\nX1 a y CD40106 VCC=10\n"
                      f"{library().models_for({'CD40106'})}\n.tran 200u\n.end")
    y = next(s for s in result.signals if s.name == "V(y)")
    assert edge(y, 5, 1e-6) * 1e5 == pytest.approx(5.9, abs=0.05)
    assert (200e-6 - edge(y, 5, 100e-6)) * 1e5 == pytest.approx(3.9, abs=0.05)


def test_supply_is_checked():
    text = "t\nX1 a y CD4069 VCC=24\nR1 y 0 1k\nV1 a 0 1\n" + library().models_for({"CD4069"})
    warnings = simulate(text + "\n.tran 1u\n.end").warnings
    assert any("24" in w and "CD4069" in w for w in warnings) and np.size(warnings) == 1
