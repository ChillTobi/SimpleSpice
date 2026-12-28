"""Writes src/simplespice/library/74hc.lib, the models of the 74HC and 74HCT logic parts.

The delays are typical values at 25 °C, VCC = 4.5 V and 50 pF from TI's datasheets. Where TI
gives a typical value only at 5 V and 15 pF, 3 ns are added. Estimated: the 74HCT112, 74HCT595,
74HC238 and 74HCT238, for which the datasheets have only the largest values.
Run it again after a change: python tools/make_74hc.py
"""

from pathlib import Path

TARGET = Path(__file__).parents[1] / "src/simplespice/library/74hc.lib"
HEADER = """\
* 74HC and 74HCT logic parts for SimpleSpice. Written by tools/make_74hc.py, do not edit.
*
* VCC is a parameter, the parts have no supply pins. Inputs: 74HC switches at VCC/2, 74HCT at
* 1.4 V. The delay and the output resistance grow as VCC falls. Every input is 3.5 pF and
* 100 megaohms, so an open input reads as low. Not modelled: supply current, input protection
* diodes, setup and hold times, spread between parts and temperature.
"""
# {part: (74HC, 74HCT)} in ns
DELAYS = {
    "00": (9, 11), "02": (9, 11), "04": (9, 14), "08": (10, 15), "10": (10, 12), "11": (10, 14),
    "14": (12, 19), "27": (10, 12), "32": (10, 15), "86": (12, 16), "132": (18, 16),
    # data, enable
    "125": ((14, 16), (11, 18)), "126": ((14, 16), (12, 13)), "244": ((13, 15), (15, 17)),
    # clock, preset or clear
    "74": ((20, 20), (20, 20)), "112": ((16, 16), (17, 17)), "164": ((23, 28), (18, 19)),
    # clock, load, H to QH
    "165": ((15, 20, 15), (20, 20, 17)),
    # shift clock, register clock, enable
    "595": ((17, 17, 15), (22, 22, 20)),
    # select, data, enable
    "151": ((30, 23, 15), (20, 19, 15)), "153": ((21, 17, 11), (17, 17, 14)),
    "157": ((18, 13, 16), (15, 15, 16)), "139": ((14, 14, 11), (17, 17, 17)),
    "138": ((18, 18, 18), (23, 23, 22)), "238": ((18, 18, 18), (21, 21, 21)),
    "4051": ((22,), (23,)),
    # clock to Q, clock to RCO, ENT to RCO
    "161": ((25, 24, 17), (19, 21, 16)), "163": ((25, 24, 17), (19, 21, 16)),
    # clock to the first output, from each output to the next
    "393": ((15, 6), (16, 6)), "4040": ((16, 5), (20, 5)), "4017": ((22,),),
    # sum, carry
    "283": ((21, 19), (25, 22)),
}
EDGE = 3                        # ns from 0 to VCC, without a load
LOAD = 3                        # ns that the edge and 50 pF add to the delay
GATES = {"00": ("AND", True, 2), "02": ("OR", True, 2), "08": ("AND", False, 2),
         "32": ("OR", False, 2), "86": ("XOR", False, 2), "10": ("AND", True, 3),
         "11": ("AND", False, 3), "27": ("OR", True, 3), "04": ("BUF", True, 1)}
DRIVERS = {"125", "126", "244", "595"}      # strong outputs


class Model:
    def __init__(self, part: str, hct: bool, pins: str) -> None:
        self.part, self.hct = part, hct
        self.count = 0
        self.pins = set(pins.lower().split())
        ohms = 114 if part in DRIVERS else 171          # 30 and 45 ohms at 4.5 V
        low, high = "1.2+0.175*(VCC-4.5)", "0.35+0.025*(VCC-4.5)"
        self.schmitt = f"Vt={{{low}}} Vh={{{high}}}" if hct else "Vt={0.456*VCC} Vh={0.1*VCC}"
        self.lines = [
            f".subckt 74{'HCT' if hct else 'HC'}{part} {pins} params: VCC=5",
            ".param k={1e-9*1.242*VCC/(VCC-1.35)**1.5}",      # 1 ns at 4.5 V
            f".param r={{{ohms}/(VCC-0.7)}} t={{{'1.4' if hct else 'VCC/2'}}}"]

    @property
    def delays(self):
        return DELAYS[self.part][self.hct]

    def add(self, line: str) -> None:
        self.lines.append(line)

    def logic(self, kind: str, inputs, q: str = "0", nq: str = "0", more: str = "") -> None:
        # nets inside must not have the name of a pin; capital letters are no difference
        for net in (*inputs, q, nq):
            assert net.lower() not in self.pins or net.isupper() or net[-1].isdigit(), net
        self.count += 1
        inputs = [*inputs, *["0"] * (5 - len(inputs))]
        self.add(f"A{self.count} {' '.join(inputs)} {nq} {q} 0 {kind} {more}".strip())

    def load(self, *pins: str) -> None:
        for pin in pins:
            self.add(f"C{pin} {pin} 0 3.5p")
            self.add(f"R{pin} {pin} 0 100Meg")

    def level(self, delay: float, ref: str = "0.5") -> str:
        """The output stage; delay is the one of the datasheet. Nets inside go from 0 to 1 V."""
        return f"Ref={ref} Vhigh={{VCC}} Td={{{delay - LOAD:g}*k}} Trise={{{EDGE}*k}} Rout={{r}}"

    def read(self, **nets: str) -> None:
        """Inputs: pin="net", or pin="/net" for one that is active low."""
        assert not self.pins & {net.strip("/") for net in nets.values()}, nets
        self.load(*nets)
        for pin, net in nets.items():
            side = {"nq": net[1:]} if net[0] == "/" else {"q": net}
            self.logic("BUF", [pin], more="Ref={t}", **side)

    def write(self, pin: str, net: str, delay: float, inverted: bool = False) -> None:
        side = {"nq": pin} if inverted else {"q": pin}
        self.logic("BUF", [net], more=self.level(delay), **side)

    def write_tristate(self, pin: str, net: str, enable: str, delay: float) -> None:
        self.logic("BUF", [net], q=f"{pin}o",
                   more=f"Ref=0.5 Vhigh={{VCC}} Td={{{delay - LOAD:g}*k}} Trise={{{EDGE}*k}}")
        self.add(f"B{pin} {pin} 0 I=(V({pin})-V({pin}o))*V({enable})/{{r}}")
        self.add(f"Rz{pin} {pin} 0 1G")

    def later(self, net: str, new: str, delay: float) -> None:
        """The net again, some ns later."""
        self.logic("BUF", [net], q=new, more=f"Td={{{max(delay, 0.01):g}*k}}")

    def text(self) -> str:
        return "\n".join([*self.lines, ".ends"])


def gate(part: str, hct: bool) -> Model:
    kind, inverted, count = GATES[part]
    pins = "ABC"[:count]
    m = Model(part, hct, " ".join(pins) + " Y")
    m.load(*pins)
    m.logic(kind, pins, **{"nq" if inverted else "q": "Y"}, more=m.level(m.delays, "{t}"))
    return m


def schmitt(part: str, hct: bool) -> Model:
    pins = "AB" if part == "132" else "A"
    m = Model(part, hct, " ".join(pins) + " Y")
    m.load(*pins)
    for pin in pins:
        m.logic("SCHMITT", [pin], q=f"{pin}s", more=m.schmitt)
    m.logic("AND", [f"{pin}s" for pin in pins], nq="Y", more=m.level(m.delays))
    return m


def tristate(part: str, hct: bool) -> Model:
    m = Model(part, hct, "A OE Y")
    data, enable = m.delays
    m.read(A="i", OE="e1" if part == "126" else "/e1")
    m.logic("BUF", ["e1"], q="en", more=f"Td={{{enable - 2:g}*k}} Trise={{2*k}}")
    m.write_tristate("Y", "i", "en", data)
    return m


def flipflop(m: Model, data: str, clock: str) -> None:
    """With PRE and CLR. Both together make both outputs high, as in the real part."""
    delay = m.delays[0]
    m.logic("AND", ["ps", "ncs"], q="s")
    m.logic("AND", ["cs", "nps"], q="r")
    m.logic("DFLOP", [data, "0", clock, "s", "r"], q="i", nq="ni")
    m.logic("OR", ["i", "ps"], q="Q", more=m.level(delay))
    m.logic("OR", ["ni", "cs"], q="NQ", more=m.level(delay))


def d_flipflop(part: str, hct: bool) -> Model:
    m = Model(part, hct, "D CLK PRE CLR Q NQ")
    m.read(D="d1", CLK="c")
    m.load("PRE", "CLR")
    m.logic("BUF", ["PRE"], q="nps", nq="ps", more="Ref={t}")
    m.logic("BUF", ["CLR"], q="ncs", nq="cs", more="Ref={t}")
    flipflop(m, "d1", "c")
    return m


def jk_flipflop(part: str, hct: bool) -> Model:
    m = Model(part, hct, "J K CLK PRE CLR Q NQ")
    m.read(J="j1", K="/nk", CLK="/c")
    m.load("PRE", "CLR")
    m.logic("BUF", ["PRE"], q="nps", nq="ps", more="Ref={t}")
    m.logic("BUF", ["CLR"], q="ncs", nq="cs", more="Ref={t}")
    m.logic("AND", ["j1", "ni"], q="d1")
    m.logic("AND", ["nk", "i"], q="d2")
    m.logic("OR", ["d1", "d2"], q="d3")
    flipflop(m, "d3", "c")
    return m


def shift_164(part: str, hct: bool) -> Model:
    outs = [f"Q{c}" for c in "ABCDEFGH"]
    m = Model(part, hct, "A B CLK CLR " + " ".join(outs))
    clock, clear = m.delays
    m.read(A="a1", B="b1", CLK="c", CLR="/r")
    m.logic("AND", ["a1", "b1"], q="s0")
    for i, out in enumerate(outs):
        m.logic("DFLOP", [f"s{i}", "0", "c", "0", "r"], q=f"s{i + 1}")
        m.write(out, f"s{i + 1}", clock)
    return m


def shift_165(part: str, hct: bool) -> Model:
    ins = "ABCDEFGH"
    m = Model(part, hct, "SER " + " ".join(ins) + " LD CLK INH QH NQH")
    m.read(SER="s0", LD="/l", CLK="c1", INH="c2")
    m.load(*ins)
    m.logic("OR", ["c1", "c2"], q="ck")
    for i, pin in enumerate(ins):
        m.logic("BUF", [pin], q=f"d{i}", nq=f"n{i}", more="Ref={t}")
        m.logic("AND", ["l", f"d{i}"], q=f"p{i}")
        m.logic("AND", ["l", f"n{i}"], q=f"r{i}")
        m.logic("DFLOP", [f"s{i}", "0", "ck", f"p{i}", f"r{i}"], q=f"s{i + 1}")
    m.write("QH", "s8", m.delays[0])
    m.write("NQH", "s8", m.delays[0], inverted=True)
    return m


def shift_595(part: str, hct: bool) -> Model:
    outs = [f"Q{c}" for c in "ABCDEFGH"]
    m = Model(part, hct, "SER SRCLK SRCLR RCLK OE " + " ".join(outs) + " QHS")
    shift, store, enable = m.delays
    m.read(SER="s0", SRCLK="c", SRCLR="/r", RCLK="rc", OE="/e1")
    m.logic("BUF", ["e1"], q="en", more=f"Td={{{enable - 2:g}*k}} Trise={{2*k}}")
    for i, out in enumerate(outs):
        m.logic("DFLOP", [f"s{i}", "0", "c", "0", "r"], q=f"s{i + 1}")
        m.logic("DFLOP", [f"s{i + 1}", "0", "rc"], q=f"o{i}")
        m.write_tristate(out, f"o{i}", "en", store)
    m.write("QHS", "s8", shift)
    return m


def selected(m: Model, pins: str, count: int, first: str = "x") -> list[list[str]]:
    """Read the select pins; the nets that are high when each number is selected."""
    m.load(*pins)
    select, data = m.delays[0], m.delays[1] if len(m.delays) > 1 else m.delays[0]
    for i, pin in enumerate(pins):
        m.logic("BUF", [pin], q=f"{first}{i}", nq=f"n{i}",
                more=f"Ref={{t}} Td={{{max(select - data, 0.01):g}*k}}")
    return [[f"{first}{i}" if n >> i & 1 else f"n{i}" for i in range(len(pins))]
            for n in range(count)]


def multiplexer(part: str, hct: bool) -> Model:
    count, select = {"151": (8, "ABC"), "153": (4, "AB"), "157": (2, "S")}[part]
    ins = ["A", "B"] if part == "157" else [f"D{i}" for i in range(count)]
    m = Model(part, hct, " ".join([*ins, *select, "G", "Y"]) + (" W" if part == "151" else ""))
    _, data, enable = m.delays
    m.read(**{pin: f"i{n}" for n, pin in enumerate(ins)}, G="/g1")
    if enable > data:
        m.later("g1", "g2", enable - data)
    terms = selected(m, select, count)
    for n, term in enumerate(terms):
        m.logic("AND", [f"i{n}", *term, "g2" if enable > data else "g1"], q=f"a{n}")
    if count == 8:
        m.logic("OR", [f"a{n}" for n in range(4)], q="o1")
        m.logic("OR", [f"a{n}" for n in range(4, 8)], q="o2")
        m.logic("OR", ["o1", "o2"], q="o")
        m.write("W", "o", data, inverted=True)
    else:
        m.logic("OR", [f"a{n}" for n in range(count)], q="o")
    m.write("Y", "o", data)
    return m


def decoder(part: str, hct: bool) -> Model:
    outs = [f"Y{i}" for i in range(4 if part == "139" else 8)]
    if part != "139":
        m = Model(part, hct, "A B C G1 G2A G2B " + " ".join(outs))
        m.read(G1="e1", G2A="/e2", G2B="/e3")
        m.logic("AND", ["e1", "e2", "e3"], q="en")
    else:
        m = Model(part, hct, "A B G " + " ".join(outs))
        m.read(G="/en")
    for out, term in zip(outs, selected(m, "AB" if part == "139" else "ABC", len(outs))):
        m.logic("AND", ["en", *term], more=m.level(m.delays[1]),
                **{"q" if part == "238" else "nq": out})
    return m


def counter(part: str, hct: bool) -> Model:
    """4 bits, all change together. The 161 clears at once, the 163 with the next clock."""
    m = Model(part, hct, "CLK CLR LD ENP ENT A B C D QA QB QC QD RCO")
    clock, carry, enable = m.delays
    m.read(CLK="ck", CLR="/r", ENP="e1", ENT="e2",
           **{pin: f"d{i}" for i, pin in enumerate("ABCD")})
    m.load("LD")
    m.logic("BUF", ["LD"], q="nl", nq="l", more="Ref={t}")
    m.logic("AND", ["e1", "e2"], q="e")
    m.logic("BUF", ["r"], nq="nr")
    for i in range(4):
        m.logic("AND", ["e", *[f"q{k}" for k in range(i)]], q=f"t{i}")
        m.logic("XOR", [f"q{i}", f"t{i}"], q=f"x{i}")
        clear = ["nr"] if part == "163" else []
        m.logic("AND", [f"x{i}", "nl", *clear], q=f"a{i}")
        m.logic("AND", [f"d{i}", "l", *clear], q=f"b{i}")
        m.logic("OR", [f"a{i}", f"b{i}"], q=f"n{i}")
        m.logic("DFLOP", [f"n{i}", "0", "ck", "0", "r" if part == "161" else "0"], q=f"q{i}")
        m.write(f"Q{'ABCD'[i]}", f"q{i}", clock)
    m.logic("AND", [f"q{i}" for i in range(4)], q="full")
    m.later("full", "late", carry - enable)
    m.logic("AND", ["late", "e2"], q="c1")
    m.write("RCO", "c1", enable)
    return m


def ripple_counter(part: str, hct: bool) -> Model:
    """Every stage is the clock of the next. Counts when CLK falls."""
    outs = [f"Q{c}" for c in ("ABCD" if part == "393" else "ABCDEFGHIJKL")]
    m = Model(part, hct, "CLK CLR " + " ".join(outs))
    first, stage = m.delays
    m.read(CLK="/n0", CLR="r")
    for i, out in enumerate(outs, 1):
        m.logic("DFLOP", [f"n{i}", "0", f"n{i - 1}", "0", "r"], q=f"s{i}", nq=f"n{i}",
                more=f"Td={{{stage}*k}}")
        m.write(out, f"s{i}", first - stage)
    return m


def decade_counter(part: str, hct: bool) -> Model:
    """One of ten outputs is high. Inside it is a ring of five flip-flops."""
    m = Model(part, hct, "CLK INH CLR " + " ".join(f"Q{i}" for i in range(10)) + " CO")
    delay = m.delays[0]
    m.read(CLK="c1", INH="/c2", CLR="r")
    m.logic("AND", ["c1", "c2"], q="ck")
    for i in range(5):
        m.logic("DFLOP", ["n4" if i == 0 else f"s{i - 1}", "0", "ck", "0", "r"],
                q=f"s{i}", nq=f"n{i}")
    terms = [("n0", "n4"), *[(f"s{i}", f"n{i + 1}") for i in range(4)],
             ("s4", "s0"), *[(f"n{i}", f"s{i + 1}") for i in range(4)]]
    for i, term in enumerate(terms):
        m.logic("AND", term, q=f"Q{i}", more=m.level(delay))
    m.write("CO", "n4", delay)
    return m


def adder(part: str, hct: bool) -> Model:
    m = Model(part, hct, "A1 A2 A3 A4 B1 B2 B3 B4 CI S1 S2 S3 S4 CO")
    total, carry = m.delays
    m.read(CI="k0", **{f"A{i}": f"x{i}" for i in range(1, 5)},
           **{f"B{i}": f"y{i}" for i in range(1, 5)})
    for i in range(1, 5):
        m.logic("XOR", [f"x{i}", f"y{i}"], q=f"h{i}")
        m.logic("AND", [f"x{i}", f"y{i}"], q=f"g{i}")
        m.logic("AND", [f"h{i}", f"k{i - 1}"], q=f"p{i}")
        m.logic("OR", [f"g{i}", f"p{i}"], q=f"k{i}")
        m.logic("XOR", [f"h{i}", f"k{i - 1}"], q=f"z{i}")
        m.write(f"S{i}", f"z{i}", total)
    m.write("CO", "k4", carry)
    return m


def analog_switch(part: str, hct: bool) -> Model:
    """The switches conduct in both directions. VEE is the most negative signal."""
    channels = [f"X{i}" for i in range(8)]
    m = Model(part, hct, "X " + " ".join(channels) + " A B C INH VEE")
    m.read(INH="/on")
    for n, term in enumerate(selected(m, "ABC", 8, "s")):
        m.logic("AND", ["on", *term], q=f"g{n}", more=f"Td={{{m.delays[0] - 5:g}*k}} Trise={{10*k}}")
        m.add(f"B{n} X{n} X I=V(X{n},X)*(V(g{n})*max({{VCC}}-V(VEE),0.1)/330+1n)")
    m.add("Rx X 0 1G")
    return m


BUILDERS = {**dict.fromkeys(GATES, gate), "14": schmitt, "132": schmitt,
            **dict.fromkeys(("125", "126", "244"), tristate), "74": d_flipflop,
            "112": jk_flipflop, "164": shift_164, "165": shift_165, "595": shift_595,
            **dict.fromkeys(("151", "153", "157"), multiplexer),
            **dict.fromkeys(("138", "139", "238"), decoder), "4051": analog_switch,
            **dict.fromkeys(("161", "163"), counter), "4017": decade_counter,
            **dict.fromkeys(("393", "4040"), ripple_counter), "283": adder}


def library() -> str:
    parts = sorted(BUILDERS, key=int)
    return "\n".join([HEADER, *(BUILDERS[part](part, hct).text() + "\n"
                                for part in parts for hct in (False, True)[:len(DELAYS[part])])])


if __name__ == "__main__":
    TARGET.write_text(library(), encoding="utf-8", newline="\n")
    print(TARGET)
