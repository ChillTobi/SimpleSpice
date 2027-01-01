"""The parts of more_logic.lib against functions written in Python."""

import importlib
import random
import sys
from pathlib import Path

import numpy as np
import pytest
from test_74hc import bits, drive

from simplespice.library import library
from simplespice.simulate import simulate

FAMILIES = {"CD": {"high": 15.0, "params": "VCC=15", "slot": 1200}, "74HC": {}, "74HCT": {},
            "74LS": {}}
SEGMENTS = "ABCDEFG"
DIGITS = ["ABCDEF", "BC", "ABDEG", "ABCDG", "BCFG", "ACDFG", "ACDEFG", "ABC", "ABCDEFG", "ABCDFG"]


def family(part):
    return next(f for f in ("74HCT", "74HC", "74LS", "CD") if part.startswith(f))


def compare(part, steps, expected, pulled=(), **options):
    """Logic levels, None is not compared."""
    settings = FAMILIES[family(part)] | options
    high = settings.get("high", 5.0)
    extra = settings.pop("extra", "") + "".join(
        f"\nRp{pin} vp {pin} 1k" for pin in pulled) + f"\nVp vp 0 {high}"
    read = drive(part, steps, extra=extra, **settings)
    for slot, outputs in enumerate(expected):
        for pin, value in (outputs or {}).items():
            level = read(pin, slot)
            top = 3.4 if family(part) == "74LS" and pin not in pulled else high
            assert level == pytest.approx(value * top, abs=0.35 if value == 0 else 0.1 * high), \
                (pin, slot, steps[slot], value)


def generator():
    folder = str(Path(__file__).parents[1] / "tools")
    sys.path.insert(0, folder)
    try:
        return importlib.import_module("make_more_logic")
    finally:
        sys.path.remove(folder)


MORE = generator()
TESTED: set[str] = set()


def parts(*names):
    """The families that have these parts: 160 is also CD40160."""
    found = [f"{f}{n}" for f in MORE.SAME for n in {*MORE.SAME[f], *MORE.NEW[f]} if n in names]
    TESTED.update(found)
    return pytest.mark.parametrize("part", sorted(found))


def test_library_file_is_up_to_date():
    assert MORE.FILE.read_text(encoding="utf-8") == MORE.library()


GATES = {"28": (2, lambda x: not any(x)), "33": (2, lambda x: not any(x)),
         "37": (2, lambda x: not all(x)),
         "40": (4, lambda x: not all(x)), "22": (4, lambda x: not all(x)), "09": (2, all),
         "12": (3, lambda x: not all(x)), "15": (3, all), "136": (2, lambda x: x[0] != x[1]),
         "266": (2, lambda x: x[0] == x[1]), "386": (2, lambda x: x[0] != x[1]),
         "4030": (2, lambda x: x[0] != x[1]), "4082": (4, all)}


@parts(*GATES)
def test_gates(logic_sim, part):
    number = part.removeprefix(family(part))
    count, rule = GATES[number]
    steps = [bits(n, "ABCD"[:count]) for n in range(1 << count)]
    compare(part, steps, [{"Y": int(rule([*s.values()]))} for s in steps],
            pulled=["Y"] if number in MORE.COLLECTOR else ())


@parts("30", "4078")
def test_eight_inputs(logic_sim, part):
    steps = [bits(n, "ABCDEFGH") for n in (0, 255, *(1 << i for i in range(8)),
                                           *(255 - (1 << i) for i in range(8)))]
    if part == "CD4078":
        want = [{"Y": int(not any(s.values())), "W": int(any(s.values()))} for s in steps]
    else:
        want = [{"Y": int(not all(s.values()))} for s in steps]
    compare(part, steps, want)


@parts("4016")
def test_switch(logic_sim, part):
    settings = FAMILIES[family(part)]
    read = drive(part, [{"C": 0}, {"C": 1}], extra="Va A 0 2", load="10k", **settings)
    assert read("B", 0) < 0.01 and 1.7 < read("B", 1) < 1.98


@parts("4008", "83")
def test_adder(logic_sim, part):
    random.seed(1)
    steps, want = [], []
    for a, b, c in [(0, 0, 0), (15, 15, 1), (15, 0, 1),
                    *((random.randrange(16), random.randrange(16), random.randrange(2))
                      for _ in range(12))]:
        steps.append(bits(a, [f"A{i}" for i in range(1, 5)]) | bits(b, [f"B{i}" for i in range(1, 5)])
                     | {"CI": c})
        want.append(bits(a + b + c, ["S1", "S2", "S3", "S4", "CO"]))
    compare(part, steps, want)


@parts("4063", "4585")
def test_comparator(logic_sim, part):
    steps, want = [], []
    for a, b in [(0, 0), (5, 4), (4, 5), (8, 7), (7, 8), (15, 15), (1, 0), (12, 10)]:
        steps.append(bits(a, [f"A{i}" for i in range(4)]) | bits(b, [f"B{i}" for i in range(4)])
                     | {"LTI": 0, "EQI": 1, "GTI": 0})
        want.append({"LT": int(a < b), "EQ": int(a == b), "GT": int(a > b)})
    compare(part, steps, want)


def run_clocked(part, steps, rule, clock="CLK", falling=False, **options):
    """rule(now, edge, state) gives the outputs; the clock changes alone in every second step."""
    now, state, want, all_steps = {}, {}, [], []
    for step in steps:
        # a latch closes before the data change
        first = [{clock: 0}] if clock == "LE" and all_steps else []
        for change in (*first, step | {clock: int(falling)}, {clock: int(not falling)}):
            edge = now.get(clock) == int(falling) and change[clock] != int(falling)
            now |= change
            all_steps.append(change)
            want.append(rule(now, edge, state))
    compare(part, all_steps, want, **options)


@parts("160", "162", "40160", "40162", "40161", "40163")
def test_counters(logic_sim, part):
    top = 10 if part.endswith(("160", "162")) else 16
    direct = part.endswith(("160", "161"))
    idle = {"CLR": 1, "LD": 1, "ENP": 1, "ENT": 1, **bits(7, "ABCD")}

    def rule(now, edge, state):
        n = state.get("n")
        if edge and n is not None and now["LD"] and now["ENP"] and now["ENT"]:
            n = (n + 1) % top
        if edge and not now["LD"]:
            n = sum(now[pin] << i for i, pin in enumerate("ABCD"))
        if not now["CLR"] and (edge or direct):
            n = 0
        state["n"] = n
        return {} if n is None else bits(n, ["QA", "QB", "QC", "QD"]) | {
            "RCO": int(n == top - 1 and now["ENT"])}
    steps = [idle | {"CLR": 0}, *[idle] * 12, idle | {"LD": 0}, *[idle] * 2, idle | {"ENP": 0},
             idle | {"ENT": 0}, idle, idle, idle | {"CLR": 0}]
    run_clocked(part, steps, rule)


@parts("192", "40192", "40193")
def test_up_down_counters(logic_sim, part):
    top = 10 if part.endswith("192") else 16
    steps = [{"UP": 1, "DOWN": 1, "CLR": 1, "LOAD": 1, **bits(7, "ABCD")}, {"CLR": 0}]
    n, want = 0, [{"QA": 0, "QD": 0}] * 2

    def outputs(up=1, down=1):
        return bits(n, ["QA", "QB", "QC", "QD"]) | {
            "CO": int(not (n == top - 1 and not up)), "BO": int(not (n == 0 and not down))}
    for pin in ["UP"] * (top + 1) + ["DOWN"] * 3:
        steps.append({pin: 0})
        want.append(outputs(up=int(pin != "UP"), down=int(pin != "DOWN")))
        n = (n + (1 if pin == "UP" else -1)) % top
        steps.append({pin: 1})
        want.append(outputs())
    n = 7
    compare(part, [*steps, {"LOAD": 0}, {"LOAD": 1}], [*want, outputs(), outputs()])


ARITHMETIC = {9: lambda a, b: a + b, 6: lambda a, b: a + (~b & 15), 0: lambda a, b: a,
              12: lambda a, b: a + a, 15: lambda a, b: a - 1 + 16, 3: lambda a, b: 15}
LOGIC = {0: lambda a, b: ~a, 1: lambda a, b: ~(a | b), 2: lambda a, b: ~a & b, 3: lambda a, b: 0,
         4: lambda a, b: ~(a & b), 5: lambda a, b: ~b, 6: lambda a, b: a ^ b, 7: lambda a, b: a & ~b,
         8: lambda a, b: ~a | b, 9: lambda a, b: ~(a ^ b), 10: lambda a, b: b, 11: lambda a, b: a & b,
         12: lambda a, b: 15, 13: lambda a, b: a | ~b, 14: lambda a, b: a | b, 15: lambda a, b: a}


@parts("181")
def test_arithmetic_logic_unit(logic_sim, part):
    steps, want, f = [], [], [f"F{i}" for i in range(4)]
    for mode, table in ((0, ARITHMETIC), (1, LOGIC)):
        for s, rule in table.items():
            for a, b, cn in ((5, 12, 1), (11, 6, 0)):
                steps.append(bits(a, [f"A{i}" for i in range(4)]) | bits(b, [f"B{i}" for i in range(4)])
                             | bits(s, [f"S{i}" for i in range(4)]) | {"M": mode, "CN": cn})
                total = rule(a, b) + (0 if mode else 1 - cn)
                out = bits(total & 15, f) | {"EQ": int(total & 15 == 15)}
                if not mode:
                    out["CN4"] = int(total < 16)
                want.append(out)
    compare(part, steps, want, pulled=["EQ"])


@parts("47", "48")
def test_numbers_to_segments(logic_sim, part):
    lit = [*DIGITS[:6], "CDEFG", *DIGITS[7:9], "ABCFG", "DEG", "CDG", "BFG", "ADFG", "DEFG", ""]
    idle = {"LT": 1, "RBI": 1, "BI": 1}
    steps = [idle | bits(n, "ABCD") for n in range(16)]
    steps += [idle | bits(0, "ABCD") | {"RBI": 0}, idle | bits(3, "ABCD") | {"RBI": 0},
              idle | bits(8, "ABCD") | {"BI": 0}, idle | bits(1, "ABCD") | {"LT": 0}]
    lit += ["", "ABCDG", "", SEGMENTS]
    on = int(part.endswith("48"))
    compare(part, steps, [{f"Q{s}": on if s in now else 1 - on for s in SEGMENTS} for now in lit],
            pulled=() if on else [f"Q{s}" for s in SEGMENTS])


@parts("145")
def test_strong_decoder(logic_sim, part):
    outs = [f"Y{i}" for i in range(10)]
    compare(part, [bits(n, "ABCD") for n in range(16)],
            [{pin: int(i != n) for i, pin in enumerate(outs)} for n in range(16)], pulled=outs)
    read = drive(part, [bits(0, "ABCD")], extra="I1 0 Y0 80m")
    assert 0.5 < read("Y0", 0) < 0.9


@parts("75")
def test_latch(logic_sim, part):
    steps = [{"D": 1, "EN": 1}, {"D": 0}, {"D": 1}, {"EN": 0}, {"D": 0}, {"EN": 1}]
    compare(part, steps, [{"Q": q, "NQ": 1 - q} for q in (1, 0, 1, 1, 1, 0)])


@parts("92", "290", "293")
def test_ripple_counters(logic_sim, part):
    outs = ["QA", "QB", "QC", "QD"]
    order = {"92": [0, 1, 2, 3, 4, 5, 8, 9, 10, 11, 12, 13], "290": range(10),
             "293": range(16)}[part[4:]]
    first = {"CKA": 1, "R1": 1, "R2": 1} | ({"S1": 0, "S2": 0} if part.endswith("290") else {})
    steps, want = [first, {"R1": 0}], [bits(0, outs)] * 2
    for i in range(len(order) + 1):
        steps += [{"CKA": 0}, {"CKA": 1}]
        want += [bits(order[(i + 1) % len(order)], outs)] * 2
    # QA to CKB; the test would put a load on CKB, which is the same net
    compare(part, steps, want, extra="Rjoin QA CKB 1")


@parts("4512", "4539")
def test_multiplexers(logic_sim, part):
    count = 8 if part == "CD4512" else 4
    pins = [f"D{i}" for i in range(count)]
    off = "INH" if count == 8 else "G"
    steps, want = [], []
    for n in range(count):
        for value in (1 << n, 255 - (1 << n)):
            steps.append(bits(value, pins) | bits(n, "ABC"[:3 if count == 8 else 2]) | {off: 0}
                         | ({"OE": 0} if count == 8 else {}))
            want.append({"Y": value >> n & 1})
    compare(part, [*steps, {off: 1, **bits(255, pins)}], [*want, {"Y": 0}])


def test_multiplexer_4512_switched_off(logic_sim):
    steps = [{"D0": 1, "A": 0, "B": 0, "C": 0, "INH": 0, "OE": oe} for oe in (0, 1)]
    read = drive("CD4512", steps, extra="Vp p 0 15\nRp p Y 20k", load="10k", **FAMILIES["CD"])
    assert read("Y", 0) > 13 and read("Y", 1) == pytest.approx(5, abs=0.1)


@parts("4014")
def test_shift_register_with_clocked_load(logic_sim, part):
    ins = [f"P{i}" for i in range(1, 9)]

    def rule(now, edge, state):
        if edge:
            state["s"] = [now[p] for p in ins] if now["PS"] else [now["SER"], *state["s"][:-1]]
        return {f"Q{i}": state["s"][i - 1] for i in (6, 7, 8)} if "s" in state else {}
    data = bits(0b10110100, ins)
    steps = [data | {"PS": 1, "SER": 0}, *({"PS": 0, "SER": b} for b in (1, 0, 1, 1, 0, 0, 1, 0, 1, 1)),
             data | {"PS": 1}]
    run_clocked(part, steps, rule)


@parts("4018")
@pytest.mark.parametrize("stage", [1, 3, 5])
def test_divider(logic_sim, part, stage):
    jam = {f"J{i}": 0 for i in range(1, 6)}
    steps = [jam | {"CLK": 0, "R": 1, "PE": 0}, {"R": 0}]
    steps += [{"CLK": c} for _ in range(4 * stage) for c in (1, 0)]
    want = [{f"NQ{stage}": 1}] * 2
    for i in range(1, 4 * stage + 1):
        phase = (i - stage) % (2 * stage)
        want += [{f"NQ{stage}": int(i < stage or phase >= stage)}] * 2
    compare(part, steps, want, extra=f"Rjoin NQ{stage} D 1")


def test_divider_loads(logic_sim):
    steps = [{"D": 0, "CLK": 0, "R": 0, "PE": 1, **bits(0b01101, [f"J{i}" for i in range(1, 6)])},
             {"PE": 0}, {"R": 1}]
    nq = [f"NQ{i}" for i in range(1, 6)]
    compare("CD4018", steps, [bits(0b10010, nq), bits(0b10010, nq), bits(31, nq)])


@parts("4019")
def test_selector(logic_sim, part):
    steps = [bits(n, ["A", "B", "KA", "KB"]) for n in range(16)]
    compare(part, steps, [{"Y": int(s["A"] and s["KA"] or s["B"] and s["KB"])} for s in steps])


@parts("4029")
@pytest.mark.parametrize("binary", [0, 1])
@pytest.mark.parametrize("up", [0, 1])
def test_counter_4029(logic_sim, part, binary, up):
    top = 16 if binary else 10
    outs = [f"Q{i}" for i in range(1, 5)]
    idle = {"CI": 0, "UD": up, "BD": binary, "PE": 0, **bits(6, [f"J{i}" for i in range(1, 5)])}

    def rule(now, edge, state):
        if edge and not now["CI"] and not now["PE"]:
            state["n"] = (state["n"] + (1 if up else -1)) % top
        if now["PE"]:
            state["n"] = 6
        n = state["n"]
        last = n == (top - 1 if up else 0)
        return bits(n, outs) | {"CO": int(not (last and not now["CI"]))}
    run_clocked(part, [idle | {"PE": 1}, *[idle] * top, idle | {"CI": 1}, idle], rule)


@parts("4026", "4033")
def test_counter_with_segments(logic_sim, part):
    display = part == "CD4026"
    idle = {"INH": 0, "R": 0, **({"DEI": 1} if display else {"RBI": 1, "LT": 0})}

    def rule(now, edge, state):
        n = state.get("n", 0)
        if edge and not now["INH"]:
            n = (n + 1) % 10
        if now["R"]:
            n = 0
        state["n"] = n
        lit = DIGITS[n]
        if display:
            more = {"DEO": now["DEI"], "UCS": int("C" in lit)}
            lit = lit if now["DEI"] else ""
        else:
            hidden = n == 0 and not now["RBI"]
            more = {"RBO": int(not hidden)}
            lit = SEGMENTS if now["LT"] else "" if hidden else lit
        return {f"Q{s}": int(s in lit) for s in SEGMENTS} | {"CO": int(n < 5)} | more
    special = [{"DEI": 0}] if display else [{"RBI": 0}, {"LT": 1}, {"RBI": 0, "R": 1}]
    run_clocked(part, [idle | {"R": 1}, *[idle] * 11, idle | {"INH": 1},
                       *(idle | s for s in special)], rule)


@parts("4031")
def test_long_shift_register(logic_sim, part):
    # a pulse, three clocks long, comes out 64 clocks later
    pins = library().models["cd4031"].split("params:")[0].split()[2:]
    text = "\n".join(["shift", "VD D 0 PWL(0 0 2u 0 2.01u 15 5u 15 5.01u 0)",
                      "VC CLK 0 PULSE(0 15 0.5u 10n 10n 0.5u 1u)",
                      "VR REC 0 0", "VM MODE 0 0", f"X1 {' '.join(pins)} CD4031 VCC=15", "RQ Q 0 1Meg",
                      "RN NQ 0 1Meg", ".tran 0 72u", library().models_for({"CD4031"}), ".end"])
    signals = {s.name.lower(): s for s in simulate(text).signals}
    q, nq = signals["v(q)"], signals["v(nq)"]
    at = np.arange(5.4, 72, 1.0) * 1e-6
    levels = np.interp(at, q.t, q.y) > 7.5
    # taken with the clocks at 2.5, 3.5 and 4.5 us, out with the 63rd clock after that
    assert [int(round(t * 1e6 - 0.4)) for t in at[levels]] == [66, 67, 68]
    assert np.all((np.interp(at, nq.t, nq.y) > 7.5) != levels)


@parts("4041")
def test_buffer_with_both_outputs(logic_sim, part):
    compare(part, [{"A": 0}, {"A": 1}], [{"Y": 0, "NY": 1}, {"Y": 1, "NY": 0}])


@parts("4099", "259")
def test_latches_with_address(logic_sim, part):
    clear = int(part == "CD4099")
    outs = [f"Q{i}" for i in range(8)]
    steps, want, state = [{"G": 1, "CLR": clear, "D": 1, **bits(0, "ABC")}, {"CLR": 1 - clear}], [
        bits(0, outs)] * 2, 0
    for n in (3, 0, 7, 5):
        state |= 1 << n
        steps += [bits(n, "ABC"), {"G": 0}, {"G": 1}]
        want += [want[-1], bits(state, outs), bits(state, outs)]
    steps += [{"D": 0, **bits(7, "ABC")}, {"G": 0}, {"G": 1}]
    want += [want[-1], *[bits(state & 127, outs)] * 2]
    compare(part, steps, want)


@parts("4076", "173")
def test_register(logic_sim, part):
    ins, outs = [f"D{i}" for i in range(4)], [f"Q{i}" for i in range(4)]
    idle = {"G1": 0, "G2": 0, "CLR": 0, "OE1": 0, "OE2": 0}

    def rule(now, edge, state):
        if edge and not now["G1"] and not now["G2"]:
            state["n"] = sum(now[p] << i for i, p in enumerate(ins))
        if now["CLR"]:
            state["n"] = 0
        return bits(state["n"], outs)
    run_clocked(part, [idle | {"CLR": 1} | bits(5, ins), idle, bits(10, ins), {"G1": 1, **bits(3, ins)},
                       {"G1": 0}], rule)


@parts("40174", "40175")
def test_flipflops(logic_sim, part):
    count = 6 if part.endswith("174") else 4
    ins = [f"D{i}" for i in range(count)]

    def rule(now, edge, state):
        if edge:
            state["n"] = [now[p] for p in ins]
        if not now["CLR"]:
            state["n"] = [0] * count
        out = {f"Q{i}": v for i, v in enumerate(state["n"])}
        return out | ({f"NQ{i}": 1 - v for i, v in enumerate(state["n"])} if count == 4 else {})
    run_clocked(part, [{"CLR": 0, **bits(0b101101, ins)}, {"CLR": 1}, bits(0b010010, ins),
                       {"CLR": 0}], rule)


@parts("40373", "40374", "533", "534", "573", "574")
def test_eight_bits(logic_sim, part):
    number = part.removeprefix(family(part))
    latch = number in ("40373", "533", "573")
    turn = 255 if number in ("533", "534") else 0
    ins, outs = [f"D{i}" for i in range(8)], [f"Q{i}" for i in range(8)]
    clock = "LE" if latch else "CLK"

    def rule(now, edge, state):
        if edge or latch and now[clock]:
            state["n"] = sum(now[p] << i for i, p in enumerate(ins))
        return bits(state["n"] ^ turn, outs) if "n" in state else {}
    run_clocked(part, [bits(0xA5, ins) | {"OE": 0}, bits(0x3C, ins), bits(0xFF, ins)], rule, clock)


@parts("40240", "40244", "368")
def test_buffers(logic_sim, part):
    steps = [{"A": a, "OE": oe} for oe in (0, 1) for a in (0, 1)]
    settings = FAMILIES[family(part)]
    high = settings.get("high", 5.0)
    read = drive(part, steps, load="10k", extra=f"Vp p 0 {high}\nRp p Y 20k", **settings)
    levels = [read("Y", i) / high for i in range(4)]
    turned = not part.endswith("244")
    assert (levels[0] > 0.6) == turned and (levels[1] > 0.6) != turned
    assert levels[2:] == pytest.approx([1 / 3, 1 / 3], abs=0.02)


@parts("40245", "645")
def test_both_directions(logic_sim, part):
    settings = FAMILIES[family(part)]
    high = settings.get("high", 5.0)
    read = drive(part, [{"DIR": 1, "OE": 0}, {"DIR": 0, "OE": 0}, {"DIR": 1, "OE": 1}], load="1k",
                 extra=f"VA a 0 {high}\nRA a A0 100\nVB b 0 {high}\nRB b B1 100", **settings)
    assert read("B0", 0) > 0.6 * high and read("A1", 1) > 0.6 * high
    assert read("B0", 2) < 0.1 * high and read("A1", 2) < 0.1 * high


@parts("40257", "258")
def test_two_to_one(logic_sim, part):
    steps = [bits(n, "ABS") | {"OE": 0} for n in range(8)]
    turn = int(part.endswith("258"))
    compare(part, steps, [{"Y": s["B" if s["S"] else "A"] ^ turn} for s in steps])


@parts("4556")
def test_decoder(logic_sim, part):
    outs = [f"Y{i}" for i in range(4)]
    compare(part, [bits(n, "AB") | {"G": g} for g in (0, 1) for n in range(4)],
            [{pin: int(g or i != n) for i, pin in enumerate(outs)} for g in (0, 1) for n in range(4)])


@parts("166")
def test_shift_register_166(logic_sim, part):
    ins = list("ABCDEFGH")

    def rule(now, edge, state):
        if edge:
            state["s"] = [now["SER"], *state["s"][:-1]] if now["LD"] else [now[p] for p in ins]
        if not now["CLR"]:
            state["s"] = [0] * 8
        return {"QH": state["s"][7]}
    run_clocked(part, [{"CLR": 0, "LD": 1, "INH": 0, "SER": 0, **bits(0b11001011, ins)},
                       {"CLR": 1, "LD": 0}, *[{"LD": 1}] * 9], rule)


@parts("4538")
def test_one_shot(logic_sim, part):
    read = drive(part, [{"A": 0, "B": 1, "CLR": 0}, {"CLR": 1}, *[{"A": 1}] * 12], high=5.0, slot=2000,
                 extra="Vt v 0 5\nRt v RC 10k\nCt RC 0 1n")
    q = read.signals["v(q)"]
    high = q.t[q.y > 2.5]
    assert high[-1] - high[0] == pytest.approx(10e-6, rel=0.05)


def test_every_part_has_a_test_and_an_entry():
    names = {f"{f}{n}" for f in MORE.SAME for n in {*MORE.SAME[f], *MORE.NEW[f]}}
    assert names == TESTED and len(names) == 81
    assert names <= {p.value for p in library().parts.values()}
