"""Writes src/simplespice/library/more_logic.lib: more CD4000, 74HC, 74HCT and 74LS parts.

Many have the function of a part that make_logic.py already knows, the others are described here.
The delays are typical ones from memory, not checked against a datasheet.
Run it again after a change: python tools/make_more_logic.py
"""

import re
from collections.abc import Callable
from pathlib import Path

import make_logic as known
from make_logic import CD, HC, HCT, LS, Model, Series

FILE = known.FOLDER / "more_logic.lib"
HEADER = """\
* More CD4000, 74HC, 74HCT and 74LS logic parts for SimpleSpice. Written by
* tools/make_more_logic.py, do not edit.
*
* VCC is a parameter, the parts have no supply pins. They behave as those in cd4000.lib, 74hc.lib
* and 74fast.lib. The delays are typical ones from memory.
"""
# part: (the part with the same function, delays in the order of make_logic.py)
SAME = {
    "CD": {
        "4030": ("4070", 140), "4082": ("21", 125), "4016": ("4066", (35,)),
        "4008": ("283", (400, 200)), "4063": ("85", (625, 500)), "4585": ("85", (430, 340)),
        "4076": ("173", (300, 150)), "4556": ("139", (220, 220, 200)),
        "4539": ("153", (210, 160, 170)), "4538": ("4538", (300,)),
        "40161": ("161", (200, 225, 125)),
        "40163": ("163", (200, 225, 125)), "40174": ("174", (150,)), "40175": ("175", (190,)),
        "40240": ("240", (90, 130)), "40244": ("244", (100, 130)),
        "40245": ("245", (100, 140)), "40257": ("257", (130, 100, 130)),
        "40373": ("373", (160, 140, 140)), "40374": ("374", (160, 160, 140)),
    },
    "74HC": {"4016": ("4066", (11,))},
    "74HCT": {"4016": ("4066", (12,))},
    "74LS": {
        "28": ("02", 12), "37": ("00", 12), "40": ("20", 12), "83": ("283", (16, 11)),
        "166": ("166", (18,)), "173": ("173", (17, 18)), "258": ("258", (16, 9, 18)),
        "259": ("259", (22,)), "290": ("90", (13, 15)), "293": ("93", (13, 9)),
        "368": ("368", (9.5, 21)), "386": ("86", 12), "533": ("533", (19, 13, 20)),
        "534": ("534", (17, 17, 20)), "573": ("373", (19, 12, 20)), "574": ("374", (17, 17, 20)),
        "645": ("245", (8, 26)),
    },
}
STRONG = {"28", "37", "40"}
# the output only pulls low
COLLECTOR = {"09": ("AND", False, 2, 20), "12": ("AND", True, 3, 16), "15": ("AND", False, 3, 20),
             "22": ("AND", True, 4, 16), "33": ("OR", True, 2, 22), "136": ("XOR", False, 2, 18),
             "266": ("XOR", True, 2, 18)}
# segments that are dark: with the numbers 0 to 9, with a 6 and a 9 of all their strokes
DARK = {"A": (1, 4), "B": (5, 6), "C": (2,), "D": (1, 4, 7), "E": (1, 3, 4, 5, 7, 9),
        "F": (1, 2, 3, 7), "G": (0, 1, 7)}
# the 7447 and 7448, with their signs for 10 to 14
DARK_47 = {"A": (1, 4, 6, 10, 11, 12, 14, 15), "B": (5, 6, 10, 11, 13, 14, 15),
           "C": (2, 10, 12, 13, 14, 15), "D": (1, 4, 7, 9, 12, 15),
           "E": (1, 3, 4, 5, 7, 9, 11, 12, 13, 15), "F": (1, 2, 3, 7, 10, 11, 15), "G": (0, 1, 7, 15)}


def same(part: str, series: Series) -> str:
    old, delays = SAME[series.name][part]
    before = series.delays.get(old)
    series.delays[old] = delays
    try:
        text = known.BUILDERS[old](old, series).text()
    finally:
        if before is None:
            del series.delays[old]
        else:
            series.delays[old] = before
    text = text.replace(f".subckt {series.name}{old} ", f".subckt {series.name}{part} ", 1)
    if part in STRONG:
        text = text.replace(".param r=50", ".param r=24")
    if part == "4016":                                  # more ohms than the 4066
        text = re.sub(r"/(2100|330)\+", lambda m: f"/{3700 if m[1] == '2100' else 800}+", text)
    if (part, series) == ("4538", CD):
        text = text.replace("Factor=0.7", "Factor=1")
    return text


def any_of(m: Model, nets: list[str], name: str, kind: str = "OR") -> str:
    """OR or AND of any number of nets."""
    while len(nets) > 5:
        m.logic(kind, nets[:5], q=f"{name}x{len(nets)}")
        nets = [*nets[5:], f"{name}x{len(nets)}"]
    m.logic(kind, nets, q=name)
    return name


def sink(m: Model, pin: str, net: str, delay: float, ohms: str = "{r}") -> None:
    """An open collector, on while the net is high."""
    late = max(delay - m.delay_of_load, 0.1)
    m.logic("BUF", [net], q=f"low{pin}", more=f"Ref=0.5 Td={{{late:g}*k}} Trise={{{m.edge}*k}}")
    m.add(f"B{pin} {pin} 0 I=V({pin})*(V(low{pin})/{ohms}+1n)")
    m.add(f"C{pin} {pin} 0 4p")


def collector_gate(part: str, series: Series) -> Model:
    kind, inverted, count, delay = COLLECTOR[part]
    pins = "ABCD"[:count]
    m = Model(part, series, " ".join(pins) + " Y")
    m.load(*pins)
    m.logic(kind, pins, **{"q" if inverted else "nq": "low1"}, more="Ref={t}")
    sink(m, "Y", "low1", delay)
    return m


def wide_gate(part: str, series: Series, delay: float) -> Model:
    """30: NAND, 4078: NOR and OR with 8 inputs."""
    m = Model(part, series, "A B C D E F G H Y" + (" W" if part == "4078" else ""))
    m.read(**{pin: f"i{n}" for n, pin in enumerate("ABCDEFGH")})
    any_of(m, [f"i{n}" for n in range(8)], "all", "OR" if part == "4078" else "AND")
    m.write("Y", "all", delay, inverted=True)
    if part == "4078":
        m.write("W", "all", delay)
    return m


def decimal_counter(part: str, series: Series, delays: tuple) -> Model:
    """160 (clears at once) and 162 (with the next clock): like the 161 and 163, but to 10."""
    m = Model(part, series, "CLK CLR LD ENP ENT A B C D QA QB QC QD RCO")
    clock, carry, enable = delays
    direct = part.endswith("160")
    m.read(CLK="ck", CLR="/r", ENP="e1", ENT="e2",
           **{pin: f"d{i}" for i, pin in enumerate("ABCD")})
    m.load("LD")
    m.logic("BUF", ["LD"], q="nl", nq="l", more="Ref={t}")
    m.logic("AND", ["e1", "e2"], q="t0")
    m.logic("BUF", ["r"], nq="nr")
    m.logic("AND", ["t0", "q0", "nq3"], q="t1")
    m.logic("AND", ["t0", "q0", "q1"], q="t2")
    m.logic("AND", ["t0", "q0", "q1", "q2"], q="u3")
    m.logic("AND", ["t0", "q0", "q3"], q="v3")
    m.logic("OR", ["u3", "v3"], q="t3")
    for i in range(4):
        m.logic("XOR", [f"q{i}", f"t{i}"], q=f"x{i}")
        clear = [] if direct else ["nr"]
        m.logic("AND", [f"x{i}", "nl", *clear], q=f"a{i}")
        m.logic("AND", [f"d{i}", "l", *clear], q=f"b{i}")
        m.logic("OR", [f"a{i}", f"b{i}"], q=f"n{i}")
        m.logic("DFLOP", [f"n{i}", "0", "ck", "0", "r" if direct else "0"], q=f"q{i}", nq=f"nq{i}")
        m.write(f"Q{'ABCD'[i]}", f"q{i}", clock)
    m.logic("AND", ["q0", "q3"], q="full")
    m.later("full", "late", carry - enable)
    m.logic("AND", ["late", "e2"], q="c1")
    m.write("RCO", "c1", enable)
    return m


def two_clocks(part: str, series: Series, delays: tuple) -> Model:
    """192: like the 193, but to 10."""
    decimal = part.endswith("192")
    series.delays[part] = delays
    m = Model(part, series, "UP DOWN CLR LOAD A B C D QA QB QC QD CO BO")
    m.read(UP="cu", DOWN="cd", CLR="rs", LOAD="/l", **{p: f"x{i}" for i, p in enumerate("ABCD")})
    m.logic("BUF", ["rs"], nq="nrs")
    m.logic("BUF", ["cu"], nq="ncu")
    m.logic("BUF", ["cd"], nq="ncd")
    m.logic("SRFLOP", ["ncu", "ncd"], q="uw", nq="dw")          # the clock that was low last
    m.logic("AND", ["cu", "cd"], q="ck")
    m.add("Vone one 0 1")
    known.up_down(m, decimal, "one")
    del series.delays[part]
    top = ["q0", "q3"] if decimal else ["q0", "q1", "q2", "q3"]
    m.logic("AND", [*top, "ncu"], nq="CO", more=m.level(delays[1]))
    m.logic("AND", ["nq0", "nq1", "nq2", "nq3", "ncd"], nq="BO", more=m.level(delays[1]))
    return m


def alu(part: str, series: Series, delay: float) -> Model:
    """181. M low: arithmetic, with CN low one more. M high: logic, bit by bit."""
    fours = [f"{name}{i}" for name in "ABS" for i in range(4)]
    m = Model(part, series, " ".join([*fours, "M CN F0 F1 F2 F3 EQ P G CN4"]))
    m.read(M="lo", CN="/c0", **{f"A{i}": f"x{i}" for i in range(4)},
           **{f"B{i}": f"y{i}" for i in range(4)}, **{f"S{i}": f"k{i}" for i in range(4)})
    for i in range(4):
        m.logic("BUF", [f"y{i}"], nq=f"z{i}")
        m.logic("AND", [f"y{i}", "k0"], q=f"ta{i}")
        m.logic("AND", [f"z{i}", "k1"], q=f"tb{i}")
        m.logic("OR", [f"x{i}", f"ta{i}", f"tb{i}"], q=f"pr{i}")
        m.logic("AND", [f"x{i}", f"z{i}", "k2"], q=f"tc{i}")
        m.logic("AND", [f"x{i}", f"y{i}", "k3"], q=f"td{i}")
        m.logic("OR", [f"tc{i}", f"td{i}"], q=f"ge{i}")
        m.logic("XOR", [f"pr{i}", f"ge{i}"], q=f"h{i}")
        m.logic("AND", [f"pr{i}", f"c{i}"], q=f"u{i}")
        m.logic("OR", [f"ge{i}", f"u{i}"], q=f"c{i + 1}")
        m.logic("OR", ["lo", f"c{i}"], q=f"v{i}")
        m.logic("XOR", [f"h{i}", f"v{i}"], q=f"o{i}")
        m.write(f"F{i}", f"o{i}", delay)
    m.write("CN4", "c4", delay, inverted=True)
    m.logic("AND", ["pr0", "pr1", "pr2", "pr3"], q="pall")
    m.write("P", "pall", delay, inverted=True)
    m.logic("AND", ["pr3", "ge2"], q="w2")
    m.logic("AND", ["pr3", "pr2", "ge1"], q="w1")
    m.logic("AND", ["pr3", "pr2", "pr1", "ge0"], q="w0")
    m.logic("OR", ["ge3", "w2", "w1", "w0"], q="gall")
    m.write("G", "gall", delay, inverted=True)
    m.logic("AND", ["o0", "o1", "o2", "o3"], nq="differ")
    sink(m, "EQ", "differ", delay)
    return m


def number_to_segments(part: str, series: Series) -> Model:
    """47: open collectors that pull the lit segments low. 48: lit segments are high."""
    m = Model(part, series, "A B C D LT RBI BI " + " ".join(f"Q{s}" for s in DARK_47))
    m.read(LT="/lamp", RBI="/zb", BI="on", **{pin: f"d{i}" for i, pin in enumerate("ABCD")})
    for i in range(4):
        m.logic("BUF", [f"d{i}"], nq=f"m{i}")
    for n in range(16):
        m.logic("AND", [f"{'d' if n >> i & 1 else 'm'}{i}" for i in range(4)], q=f"is{n}")
    m.logic("AND", ["is0", "zb"], q="zero")
    for name, numbers in DARK_47.items():
        net = any_of(m, [*(f"is{n}" for n in numbers), "zero"], f"dk{name}")
        m.logic("BUF", [net], nq=f"sh{name}")
        m.logic("OR", [f"sh{name}", "lamp"], q=f"li{name}")
        m.logic("AND", [f"li{name}", "on"], q=f"lit{name}")
        if part == "47":
            sink(m, f"Q{name}", f"lit{name}", 60)
        else:
            m.write(f"Q{name}", f"lit{name}", 60)
    return m


def strong_decoder(part: str, series: Series) -> Model:
    """145: one of ten open collectors for 80 mA."""
    outs = [f"Y{i}" for i in range(10)]
    m = Model(part, series, "A B C D " + " ".join(outs))
    m.read(**{pin: f"d{i}" for i, pin in enumerate("ABCD")})
    for i in range(4):
        m.logic("BUF", [f"d{i}"], nq=f"m{i}")
    for n, out in enumerate(outs):
        m.logic("AND", [f"{'d' if n >> i & 1 else 'm'}{i}" for i in range(4)], q=f"is{n}")
        sink(m, out, f"is{n}", 30, "9")
    return m


def latch_75(part: str, series: Series) -> Model:
    m = Model(part, series, "D EN Q NQ")
    m.read(D="d1", EN="op")
    known.latch(m, "d1", "op", "o1")
    m.write("Q", "o1", 12)
    m.write("NQ", "o1", 10, inverted=True)
    return m


def counter_92(part: str, series: Series) -> Model:
    """A counter to 2 (clock CKA) and one to 6 (clock CKB), which counts 0 1 2 4 5 6."""
    m = Model(part, series, "CKA CKB R1 R2 QA QB QC QD")
    m.read(CKA="/ca", CKB="/cb", R1="ra", R2="rb")
    m.logic("AND", ["ra", "rb"], q="rs")
    m.logic("DFLOP", ["nq0", "0", "ca", "0", "rs"], q="q0", nq="nq0")
    m.logic("AND", ["nq1", "nq2"], q="x1")
    m.logic("DFLOP", ["x1", "0", "cb", "0", "rs"], q="q1", nq="nq1")
    m.logic("DFLOP", ["q1", "0", "cb", "0", "rs"], q="q2", nq="nq2")
    m.logic("DFLOP", ["nq3", "0", "nq2", "0", "rs"], q="q3", nq="nq3", more="Td={9*k}")
    for i, pin in enumerate(("QA", "QB", "QC", "QD")):
        m.write(pin, f"q{i}", 13)
    return m


def multiplexer_4512(part: str, series: Series) -> Model:
    ins = [f"D{i}" for i in range(8)]
    m = Model(part, series, " ".join([*ins, "A B C INH OE Y"]))
    m.read(INH="/go", OE="/e1", A="s0", B="s1", C="s2", **{pin: f"i{n}" for n, pin in enumerate(ins)})
    m.logic("BUF", ["e1"], q="en", more="Td={40*k} Trise={20*k}")
    for i in range(3):
        m.logic("BUF", [f"s{i}"], nq=f"n{i}")
    for n in range(8):
        term = [f"{'s' if n >> i & 1 else 'n'}{i}" for i in range(3)]
        m.logic("AND", [f"i{n}", "go", *term], q=f"a{n}")
    m.write_tristate("Y", any_of(m, [f"a{n}" for n in range(8)], "sum"), "en", 200)
    return m


def shift_4014(part: str, series: Series) -> Model:
    """Like the 4021, but it loads with the clock."""
    ins = [f"P{i}" for i in range(1, 9)]
    m = Model(part, series, "SER CLK PS " + " ".join(ins) + " Q6 Q7 Q8")
    m.read(SER="s0", CLK="ck", PS="l", **{pin: f"x{i}" for i, pin in enumerate(ins)})
    m.logic("BUF", ["l"], nq="nl")
    for i in range(8):
        m.logic("AND", ["l", f"x{i}"], q=f"u{i}")
        m.logic("AND", ["nl", f"s{i}"], q=f"v{i}")
        m.logic("OR", [f"u{i}", f"v{i}"], q=f"w{i}")
        m.logic("DFLOP", [f"w{i}", "0", "ck"], q=f"s{i + 1}")
    for i in (6, 7, 8):
        m.write(f"Q{i}", f"s{i}", 160)
    return m


def divider_4018(part: str, series: Series) -> Model:
    """Five flip-flops in a row. NQ1 to NQ5 back to D divide by 2 to 10."""
    jam, outs = [f"J{i}" for i in range(1, 6)], [f"NQ{i}" for i in range(1, 6)]
    m = Model(part, series, " ".join(["D CLK R PE", *jam, *outs]))
    m.read(D="s0", CLK="ck", R="rs", PE="l", **{pin: f"x{i}" for i, pin in enumerate(jam, 1)})
    m.logic("BUF", ["rs"], nq="nrs")
    for i, out in enumerate(outs, 1):
        m.logic("BUF", [f"x{i}"], nq=f"y{i}")
        m.logic("AND", ["l", f"x{i}", "nrs"], q=f"u{i}")
        m.logic("AND", ["l", f"y{i}"], q=f"v{i}")
        m.logic("OR", [f"v{i}", "rs"], q=f"w{i}")
        m.logic("DFLOP", [f"s{i - 1}", "0", "ck", f"u{i}", f"w{i}"], q=f"s{i}")
        m.write(out, f"s{i}", 200, inverted=True)
    return m


def select_4019(part: str, series: Series) -> Model:
    m = Model(part, series, "A B KA KB Y")
    m.read(A="a1", B="b1", KA="k1", KB="k2")
    m.logic("AND", ["a1", "k1"], q="u1")
    m.logic("AND", ["b1", "k2"], q="u2")
    m.logic("OR", ["u1", "u2"], q="o1")
    m.write("Y", "o1", 150)
    return m


def counter_4029(part: str, series: Series) -> Model:
    """BD high: 4 bits, low: decimal. UD high: up."""
    jam, outs = [f"J{i}" for i in range(1, 5)], [f"Q{i}" for i in range(1, 5)]
    m = Model(part, series, " ".join(["CLK CI UD BD PE", *jam, *outs, "CO"]))
    m.read(CLK="ck", CI="/en", UD="uw", BD="bi", PE="l", **{p: f"x{i}" for i, p in enumerate(jam)})
    m.logic("BUF", ["uw"], nq="dw")
    m.logic("BUF", ["bi"], nq="de")
    m.logic("OR", ["bi", "nf3"], q="ok1")                       # decimal: 9 goes to 0
    m.logic("OR", ["f2", "f3"], q="z23")
    m.logic("OR", ["f1", "z23", "bi"], q="z123")                # and 0 to 9
    m.logic("OR", ["z23", "bi"], q="y23")
    m.logic("AND", ["uw", "f0", "ok1"], q="g1")
    m.logic("AND", ["dw", "nf0", "z123"], q="h1")
    m.logic("AND", ["uw", "f0", "f1"], q="g2")
    m.logic("AND", ["dw", "nf0", "nf1", "y23"], q="h2")
    m.logic("AND", ["uw", "f0", "f1", "f2"], q="g3")
    m.logic("AND", ["uw", "f0", "f3", "de"], q="k3")
    m.logic("AND", ["dw", "nf0", "nf1", "nf2"], q="h3")
    m.logic("BUF", ["en"], q="t0")
    for i in range(1, 4):
        m.logic("OR", [f"g{i}", f"h{i}", *(["k3"] if i == 3 else [])], q=f"w{i}")
        m.logic("AND", [f"w{i}", "en"], q=f"t{i}")
    for i, out in enumerate(outs):
        m.logic("BUF", [f"x{i}"], nq=f"y{i}")
        m.logic("AND", ["l", f"x{i}"], q=f"p{i}")
        m.logic("AND", ["l", f"y{i}"], q=f"r{i}")
        m.logic("XOR", [f"f{i}", f"t{i}"], q=f"d{i}")
        m.logic("DFLOP", [f"d{i}", "0", "ck", f"p{i}", f"r{i}"], q=f"f{i}", nq=f"nf{i}")
        m.write(out, f"f{i}", 250)
    m.logic("AND", ["uw", "f0", "f1", "f2", "f3"], q="e1")
    m.logic("AND", ["uw", "f0", "f3", "de"], q="e2")
    m.logic("AND", ["dw", "nf0", "nf1", "nf2", "nf3"], q="e3")
    m.logic("OR", ["e1", "e2", "e3"], q="end1")
    m.logic("AND", ["en", "end1"], nq="CO", more=m.level(280))
    return m


def segment_counter(part: str, series: Series) -> Model:
    """A counter to 10 with the outputs for 7 segments. 4026: DEI low is dark.
    4033: RBI low makes a 0 dark, LT high lights all."""
    display = part == "4026"
    m = Model(part, series, "CLK INH R " + ("DEI " if display else "RBI LT ")
              + " ".join(f"Q{s}" for s in DARK) + " CO " + ("DEO UCS" if display else "RBO"))
    m.read(CLK="ck1", INH="/ck2", R="rs", **({"DEI": "on"} if display else {"RBI": "/zb", "LT": "lamp"}))
    m.logic("AND", ["ck1", "ck2"], q="ck")
    for i in range(5):
        m.logic("DFLOP", ["n4" if i == 0 else f"s{i - 1}", "0", "ck", "0", "rs"],
                q=f"s{i}", nq=f"n{i}")
    terms = [("n0", "n4"), *((f"s{i}", f"n{i + 1}") for i in range(4)),
             ("s4", "s0"), *((f"n{i}", f"s{i + 1}") for i in range(4))]
    for n, term in enumerate(terms):
        m.logic("AND", term, q=f"is{n}")
    if not display:
        m.logic("AND", ["is0", "zb"], q="zero")
        m.write("RBO", "zero", 500, inverted=True)
    for name, numbers in DARK.items():
        nets = [f"is{n}" for n in numbers] + ([] if display else ["zero"])
        m.logic("BUF", [any_of(m, nets, f"dk{name}")], nq=f"sh{name}")
        m.logic("AND" if display else "OR", [f"sh{name}", "on" if display else "lamp"],
                q=f"lit{name}")
        m.write(f"Q{name}", f"lit{name}", 350)
    m.write("CO", "n4", 250)
    if display:
        m.write("DEO", "on", 200)
        m.write("UCS", "shC", 350)
    return m


def both_4041(part: str, series: Series) -> Model:
    m = Model(part, series, "A Y NY")
    m.read(A="i1")
    m.write("Y", "i1", 75)
    m.write("NY", "i1", 75, inverted=True)
    return m


def latch_4099(part: str, series: Series) -> Model:
    """Like the 259, but CLR is active high."""
    series.delays["259"] = (200,)
    m = known.latch_259("259", series)
    del series.delays["259"]
    m.lines[0] = m.lines[0].replace("CD259", "CD4099")
    at = next(i for i, line in enumerate(m.lines) if re.match(r"A\d+ CLR ", line))
    assert m.lines[at].count(" rs 0 0 BUF") == 1
    m.lines[at] = m.lines[at].replace(" rs 0 0 BUF", " 0 rs 0 BUF")
    return m


def shift_4031(part: str, series: Series) -> Model:
    """64 stages. With MODE high the input is REC."""
    m = Model(part, series, "D REC MODE CLK Q NQ")
    m.read(D="d1", REC="d2", MODE="m2", CLK="ck")
    m.logic("BUF", ["m2"], nq="m1")
    m.logic("AND", ["d1", "m1"], q="u1")
    m.logic("AND", ["d2", "m2"], q="u2")
    m.logic("OR", ["u1", "u2"], q="s0")
    for i in range(64):
        m.logic("DFLOP", [f"s{i}", "0", "ck"], q=f"s{i + 1}")
    m.write("Q", "s64", 250)
    m.write("NQ", "s64", 250, inverted=True)
    return m


NEW: dict[str, dict[str, Callable[[str, Series], Model]]] = {
    "CD": {
        "4014": shift_4014, "4018": divider_4018, "4019": select_4019, "4026": segment_counter,
        "4029": counter_4029, "4031": shift_4031, "4033": segment_counter, "4041": both_4041,
        "4078": lambda p, s: wide_gate(p, s, 150), "4099": latch_4099, "4512": multiplexer_4512,
        "40160": lambda p, s: decimal_counter(p, s, (200, 225, 125)),
        "40162": lambda p, s: decimal_counter(p, s, (200, 225, 125)),
        "40192": lambda p, s: two_clocks(p, s, (250, 200)),
        "40193": lambda p, s: two_clocks(p, s, (250, 200)),
    },
    "74HC": {
        "30": lambda p, s: wide_gate(p, s, 13),
        "160": lambda p, s: decimal_counter(p, s, (22, 24, 14)),
        "162": lambda p, s: decimal_counter(p, s, (22, 24, 14)),
        "181": lambda p, s: alu(p, s, 35), "192": lambda p, s: two_clocks(p, s, (40, 24)),
    },
    "74HCT": {
        "30": lambda p, s: wide_gate(p, s, 15),
        "160": lambda p, s: decimal_counter(p, s, (25, 28, 17)),
        "162": lambda p, s: decimal_counter(p, s, (25, 28, 17)),
        "181": lambda p, s: alu(p, s, 38), "192": lambda p, s: two_clocks(p, s, (20, 14)),
    },
    "74LS": {
        **dict.fromkeys(COLLECTOR, collector_gate), "30": lambda p, s: wide_gate(p, s, 12),
        "47": number_to_segments, "48": number_to_segments, "75": latch_75, "92": counter_92,
        "145": strong_decoder, "160": lambda p, s: decimal_counter(p, s, (16, 19, 9)),
        "162": lambda p, s: decimal_counter(p, s, (16, 19, 9)), "181": lambda p, s: alu(p, s, 24),
        "192": lambda p, s: two_clocks(p, s, (28, 17)),
    },
}


def library() -> str:
    texts = [HEADER]
    for series in (CD, HC, HCT, LS):
        for part in sorted({*SAME[series.name], *NEW[series.name]}, key=int):
            text = same(part, series) if part in SAME[series.name] else \
                NEW[series.name][part](part, series).text()
            texts.append(text + "\n")
    return "\n".join(texts)


if __name__ == "__main__":
    Path(FILE).write_text(library(), encoding="utf-8", newline="\n")
    print(FILE)
