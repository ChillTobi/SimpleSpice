"""The logic parts added later: encoders, up/down counters, one-shots, latches and wide gates."""

import numpy as np
import pytest
from test_74hc import bits, check, drive, edge

from simplespice.library import library
from simplespice.simulate import simulate

FAST = {"high": 15.0, "params": "VCC=15", "slot": 800}


def options(name):
    return FAST if name.startswith("CD") else {}


def number(read, pins, slot, high):
    return sum((read(pin, slot) > high / 2) << i for i, pin in enumerate(pins))


@pytest.mark.parametrize("name, count, rule", [
    ("74HC20", 4, lambda *x: not all(x)), ("74HC21", 4, lambda *x: all(x)),
    ("74HC4002", 4, lambda *x: not any(x)), ("CD4002", 4, lambda *x: not any(x)),
    ("CD4012", 4, lambda *x: not all(x)), ("CD4072", 4, lambda *x: any(x)),
    ("74HC4075", 3, lambda *x: any(x)), ("CD4075", 3, lambda *x: any(x)),
    ("74HC7266", 2, lambda a, b: a == b), ("CD4077", 2, lambda a, b: a == b)])
def test_wide_gates(logic_sim, name, count, rule):
    steps = [bits(n, "ABCD"[:count]) for n in range(1 << count)]
    check(name, steps, [{"Y": int(rule(*s.values()))} for s in steps], **options(name))


def test_nand_with_eight_inputs(logic_sim):
    steps = [bits(255, "ABCDEFGH"), *[bits(255 - (1 << i), "ABCDEFGH") for i in range(8)]]
    check("CD4068", steps, [{"Y": int(i > 0), "W": int(i == 0)} for i in range(9)], **FAST)


@pytest.mark.parametrize("name", ["74HC73", "74HC109", "74HCT109"])
def test_jk_flipflops(logic_sim, name):
    old = name == "74HC73"
    idle, active, k = (1, 0, "K") if old else (0, 1, "NK")
    on = {"J": 0, k: 0 if old else 1, "CLK": idle, "CLR": 0, **({} if old else {"PRE": 1})}
    steps, expected, q = [on, {"CLR": 1}], [{"Q": 0, "NQ": 1}] * 2, 0
    for j, kk in ((1, 0), (0, 0), (0, 1), (1, 1), (1, 1), (0, 0)):
        q = {(1, 0): 1, (0, 0): q, (0, 1): 0, (1, 1): 1 - q}[j, kk]
        steps += [{"J": j, k: kk if old else 1 - kk}, {"CLK": active}, {"CLK": idle}]
        expected += [{}, {"Q": q, "NQ": 1 - q}, {"Q": q}]
    check(name, steps, expected)


@pytest.mark.parametrize("name, count", [("74HC174", 6), ("74HC175", 4)])
def test_several_d_flipflops(logic_sim, name, count):
    data, outs = [f"D{i}" for i in range(count)], [f"Q{i}" for i in range(count)]
    word = 0b101101 & ((1 << count) - 1)
    result = bits(word, outs)
    if count == 4:
        result |= {f"N{p}": 1 - v for p, v in result.items()}
    check(name, [{**bits(word, data), "CLK": 0, "CLR": 0}, {"CLR": 1}, {"CLK": 1}, bits(0, data),
                 {"CLR": 0}],
          [bits(0, outs), bits(0, outs), result, result, bits(0, outs)])


@pytest.mark.parametrize("name", ["74HC148", "CD4532"])
def test_priority_encoder(logic_sim, name):
    low = name == "74HC148"
    pins, outs = [f"D{i}" for i in range(8)], ["A0", "A1", "A2", "GS", "EO"]
    steps, expected = [], []
    for enabled, word in [(1, 0), (0, 255), *[(1, (1 << n) | (0b0110101 & ((1 << n) - 1)))
                                               for n in range(8)]]:
        found = enabled and word > 0
        value = (word.bit_length() - 1 if found else 0) | found << 3 | (enabled and not word) << 4
        steps.append(bits(word ^ 255 if low else word, pins) | {"EI": 1 - enabled if low else enabled})
        expected.append(bits(value ^ 31 if low else value, outs))
    check(name, steps, expected, **options(name))


@pytest.mark.parametrize("name", ["74HC154", "74HCT154", "74HC4514", "CD4514"])
def test_decoder_with_16_outputs(logic_sim, name):
    outs = [f"Y{i}" for i in range(16)]
    low = "154" in name
    on, off = ({"G1": 0, "G2": 0}, {"G2": 1}) if low else ({"LE": 1, "INH": 0}, {"INH": 1})
    flip = 0xffff if low else 0
    steps = [bits(n, "ABCD") | on for n in range(16)] + [off]
    check(name, steps, [bits((1 << n) ^ flip, outs) for n in range(16)] + [bits(flip, outs)],
          **options(name))


def test_decoder_holds_its_number(logic_sim):
    outs = [f"Y{i}" for i in range(16)]
    check("CD4514", [bits(5, "ABCD") | {"LE": 1, "INH": 0}, {"LE": 0}, bits(9, "ABCD"), {"LE": 1}],
          [bits(1 << n, outs) for n in (5, 5, 5, 9)], **FAST)


def test_decoder_4555(logic_sim):
    outs = [f"Y{i}" for i in range(4)]
    check("CD4555", [bits(n, "AB") | {"G": 0} for n in range(4)] + [{"G": 1}],
          [bits(1 << n, outs) for n in range(4)] + [bits(0, outs)], **FAST)


@pytest.mark.parametrize("name, top", [("74HC190", 10), ("74HC191", 16), ("CD4510", 10),
                                       ("CD4516", 16)])
def test_up_down_counter(logic_sim, name, top):
    cd = name.startswith("CD")
    up, down, load = ({"UD": 1}, {"UD": 0}, "PE") if cd else ({"DU": 0}, {"DU": 1}, "LOAD")
    held, enable = (1, "CI") if cd else (0, "CTEN")
    start = {"CLK": 0, enable: 0, load: held, **bits(top - 3, "ABCD"), **up, **({"R": 0} if cd else {})}
    steps, expected = [start, {load: 1 - held}], [top - 3] * 2
    n = top - 3
    for direction, change in ((up, 1), (down, -1)):
        steps.append(direction)
        expected.append(n)
        for _ in range(5):
            n = (n + change) % top
            steps += [{"CLK": 1}, {"CLK": 0}]
            expected += [n, n]
    steps += [{enable: 1}, {"CLK": 1}]
    expected += [n, n]
    read = drive(name, steps, options(name).get("high", 5.0), options(name).get("params", ""),
                 slot=options(name).get("slot", 200))
    high = 15 if cd else 5
    assert [number(read, ["QA", "QB", "QC", "QD"], i, high) for i in range(len(steps))] == expected
    for i, value in enumerate(expected[:-2]):
        going_up = i < 2 + 11
        end = value == (top - 1 if going_up else 0)
        if cd:
            assert (read("CO", i) < 1) == end, i
        else:
            assert (read("MAX", i) > 4) == end, i
            assert (read("RCO", i) < 1) == (end and steps[i].get("CLK", 0) == 0), i


def test_counter_193(logic_sim):
    steps = [{"UP": 1, "DOWN": 1, "CLR": 1, "LOAD": 1, **bits(14, "ABCD")}, {"CLR": 0},
             {"LOAD": 0}, {"LOAD": 1}]
    expected = [0, 0, 14, 14]
    n = 14
    for pin, change in (("UP", 1), ("UP", 1), ("UP", 1), ("DOWN", -1), ("DOWN", -1), ("DOWN", -1),
                        ("UP", 1)):
        steps += [{pin: 0}, {pin: 1}]
        expected += [n, (n + change) % 16]
        n = (n + change) % 16
    read = drive("74HC193", steps)
    assert [number(read, ["QA", "QB", "QC", "QD"], i, 5) for i in range(len(steps))] == expected
    for i, value in enumerate(expected):
        assert (read("CO", i) < 1) == (value == 15 and steps[i].get("UP") == 0), i
        assert (read("BO", i) < 1) == (value == 0 and steps[i].get("DOWN") == 0), i


def test_shift_register_194(logic_sim):
    outs = ["QA", "QB", "QC", "QD"]
    steps = [{"CLK": 0, "CLR": 0, "S0": 1, "S1": 1, "SR": 1, "SL": 0, **bits(0b0110, "ABCD")},
             {"CLR": 1}]
    words = [0, 0]
    for mode, word in ((3, 0b0110), (1, 0b1101), (0, 0b1101), (2, 0b0110)):
        steps += [{"S0": mode & 1, "S1": mode >> 1}, {"CLK": 1}, {"CLK": 0}]
        words += [words[-1], word, word]
    check("74HC194", steps, [bits(w, outs) for w in words])


def test_shift_register_4021(logic_sim):
    word = 0b10110010
    steps = [{"SER": 0, "CLK": 0, "PS": 1, **bits(word, [f"P{i}" for i in range(1, 9)])}, {"PS": 0}]
    expected = [bits(word >> 5, ["Q6", "Q7", "Q8"])] * 2
    for i in range(1, 6):
        steps += [{"CLK": 1}, {"CLK": 0}]
        expected += [bits((word << i & 255) >> 5, ["Q6", "Q7", "Q8"])] * 2
    check("CD4021", steps, expected, **FAST)


def test_counters_4022_and_4024(logic_sim):
    steps = [{"CLK": 0, "INH": 0, "CLR": 1}, {"CLR": 0}]
    outs = [*(f"Q{i}" for i in range(8)), "CO"]
    expected = [bits(1 | 256, outs)] * 2
    for n in range(1, 10):
        steps += [{"CLK": 1}, {"CLK": 0}]
        expected += [bits(1 << n % 8 | (n % 8 < 4) << 8, outs)] * 2
    check("CD4022", steps, expected, **FAST)
    for name in ("74HC4024", "CD4024"):
        steps = [{"CLK": 0, "CLR": 1}, {"CLR": 0}] + [{"CLK": 1}, {"CLK": 0}] * 9
        words = [0, 0] + [n for k in range(9) for n in (k, k + 1)]
        check(name, steps, [bits(w, [f"Q{i}" for i in range(1, 8)]) for w in words], **options(name))


def test_multiplexers_with_switched_outputs(logic_sim):
    word = 0b10110010
    data = bits(word, [f"D{i}" for i in range(8)])
    steps = [{**data, **bits(n, "ABC"), "OE": 0} for n in range(8)] + [{"OE": 1}]
    check("74HC251", steps, [{"Y": word >> n & 1, "W": 1 - (word >> n & 1)} for n in range(8)]
          + [{"Y": 0, "W": 0}], load="100k")
    check("74HC257", [{"A": 1, "B": 0, "S": 0, "OE": 0}, {"S": 1}, {"B": 1}, {"OE": 1}],
          [{"Y": 1}, {"Y": 0}, {"Y": 1}, {"Y": 0}], load="100k")


@pytest.mark.parametrize("name, inverted", [("74HC240", 1), ("74HC367", 0), ("CD4503", 0)])
def test_buffers(logic_sim, name, inverted):
    check(name, [{"A": 1, "OE": 0}, {"A": 0}, {"A": 1 - inverted}, {"OE": 1}],
          [{"Y": 1 - inverted}, {"Y": inverted}, {"Y": 1}, {"Y": 0}], load="1Meg", margin=0.1,
          **options(name))


@pytest.mark.parametrize("name", ["74HC280", "74HCT280"])
def test_parity(logic_sim, name):
    words = [0, 1, 3, 0b101010101, 511, 510]
    check(name, [bits(w, "ABCDEFGHI") for w in words],
          [{"ODD": w.bit_count() % 2, "EVEN": 1 - w.bit_count() % 2} for w in words])


def test_equal_numbers(logic_sim):
    p, q = [f"P{i}" for i in range(8)], [f"Q{i}" for i in range(8)]
    pairs = [(77, 77), *[(77, 77 ^ (1 << i)) for i in range(8)], (0, 0)]
    check("74HC688", [{**bits(a, p), **bits(b, q), "G": 0} for a, b in pairs] + [{"G": 1}],
          [{"EQ": int(a != b)} for a, b in pairs] + [{"EQ": 1}])


def test_latches(logic_sim):
    data, outs = [f"D{i}" for i in range(4)], [f"Q{i}" for i in range(4)]
    check("CD4042", [{**bits(5, data), "CLK": 1, "POL": 1}, {"CLK": 0}, bits(10, data), {"POL": 0},
                     {"CLK": 1}, bits(3, data)],
          [{**bits(w, outs), **{f"N{p}": 1 - v for p, v in bits(w, outs).items()}}
           for w in (5, 5, 5, 10, 10, 10)], **FAST)
    check("CD4043", [{"S": 1, "R": 0, "EN": 1}, {"S": 0}, {"R": 1}, {"R": 0}, {"S": 1, "R": 1},
                     {"EN": 0}],
          [{"Q": q} for q in (1, 1, 0, 0, 1, 0)], load="1Meg", margin=0.1, **FAST)
    check("CD4044", [{"S": 0, "R": 1, "EN": 1}, {"S": 1}, {"R": 0}, {"R": 1}, {"S": 0, "R": 0}],
          [{"Q": q} for q in (1, 1, 0, 0, 0)], load="1Meg", margin=0.1, **FAST)


def test_analog_multiplexer_with_16_channels(logic_sim):
    lines = [f"V{i} X{i} 0 {i / 2 + 0.25}" for i in range(16)]
    pins = library().models["cd4067"].split("params:")[0].split()[2:]
    lines += [f"V{p} {p} 0 PULSE(0 10 {20 << i}u 1n 1n {20 << i}u "
    f"{40 << i}u)" for i, p in enumerate("ABCD")]
    text = "\n".join(["t", *lines, "Vinh INH 0 0", "Rx X 0 100k", f"X1 {' '.join(pins)} CD4067 VCC=10",
                      library().models_for({"CD4067"}), ".tran 0 320u", ".end"])
    x = {s.name.lower(): s for s in simulate(text).signals}["v(x)"]
    for i in range(16):
        assert float(np.interp((i * 20 + 15) * 1e-6, x.t, x.y)) == pytest.approx(i / 2 + 0.25, rel=0.01)


def pulses(name, vcc, trigger, stop, extra=""):
    pins = library().models[name.lower()].split("params:")[0].split()[2:]
    text = "\n".join(["t", f"Vcc vcc 0 {vcc}", "R1 vcc RC 10k", "C1 RC 0 10n", *trigger, "RQ Q 0 10Meg",
                      "RNQ NQ 0 10Meg", f"X1 {' '.join(pins)} {name} VCC={vcc}",
                      library().models_for({name}), f".tran 0 {stop}", ".end"])
    q = {s.name.lower(): s for s in simulate(text).signals}["v(q)"]
    high = q.y > vcc / 2
    at = q.t[1:][high[1:] != high[:-1]]
    return list(at[::2]), list(at[1::2] - at[::2])


@pytest.mark.parametrize("name, factor", [("74HC123", 0.45), ("74HCT123", 0.45), ("74HC4538", 0.7),
                                          ("74HCT4538", 0.7), ("CD4098", 0.5)])
def test_monostable(logic_sim, name, factor):
    other = "Va A 0 0" if "123" in name else "Vb B 0 5"
    pin = "B" if "123" in name else "A"
    start, width = pulses(name, 5, [other, f"V1 {pin} 0 PULSE(0 5 20u 5n 5n 5u 200u)", "Vr CLR 0 "
    "5"], "390u")
    assert len(start) == 2 and start[0] == pytest.approx(20e-6, abs=1e-6)
    assert width == pytest.approx([factor * 100e-6] * 2, rel=0.03)
    # a second trigger makes the pulse longer, CLR ends it
    twice = [other, f"V1 {pin} 0 PULSE(0 5 20u 5n 5n 5u 25u 2)"]
    assert pulses(name, 5, [*twice, "Vr CLR 0 5"], "200u")[1] == \
        pytest.approx([factor * 100e-6 + 25e-6], rel=0.04)
    assert pulses(name, 5, [*twice, "Vr CLR 0 PWL(0 5 50u 5 50.01u 0)"], "200u")[1] == \
        pytest.approx([30e-6], rel=0.02)


@pytest.mark.parametrize("name, pin, steps, ns", [
    ("74HC154", "Y1", [{"A": 0, "B": 0, "C": 0, "D": 0, "G1": 0, "G2": 0}, {"A": 1}], 17),
    ("74HC174", "Q0", [{"D0": 1, "CLK": 0, "CLR": 1}, {"CLK": 1}], 17),
    ("74HCT280", "ODD", [{"A": 0}, {"A": 1}], 22)])
def test_delays(logic_sim, name, pin, steps, ns):
    read = drive(name, steps, 4.5, "VCC=4.5", extra=f"Cl {pin} 0 50p")
    ref = 1.3 if "HCT" in name else 2.25
    out, source = (read.signals[f"v({p.lower()})"] for p in (pin, next(iter(steps[1]))))
    assert (edge(out, ref, 190e-9) - edge(source, ref, 190e-9)) * 1e9 == pytest.approx(ns, abs=2.5)
