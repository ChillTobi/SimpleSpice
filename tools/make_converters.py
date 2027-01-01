"""Writes library/converters.lib: ADCs, DACs and an SPI master.

    python tools/make_converters.py

The parts speak the protocol of their datasheet: chip select, clock, leading zeros, control
bits. Inside, logic signals go from 0 to 1 V against ground. An ADC keeps the ratio of input
and reference in a capacitor. Its bits come from floor(), so 16 bits need no more parts than 8.
"""

from __future__ import annotations

from pathlib import Path

HEADER = """* ADCs, DACs and an SPI master for SimpleSpice.
* Written by tools/make_converters.py, do not edit.
*
* The formats and delays are those of TI's datasheets. The MCP types are written from memory.
* Without errors: no offset, noise or nonlinearity, only the steps of the real number of bits.
*
"""


class Model:
    def __init__(self, name: str, pins: str, params: str = "") -> None:
        self.lines = [f".subckt {name} {pins}" + (f" params: {params}" if params else "")]
        self.count = 0
        self.relative = False           # inputs that go with the supply, for parts below 2.7 V

    def add(self, *lines: str) -> None:
        self.lines += lines

    def gate(self, kind: str, inputs: str, q: str = "0", nq: str = "0", options: str = "") -> None:
        self.count += 1
        wires = (inputs.split() + ["0"] * 5)[:5]
        self.add(f"A{self.count} {' '.join(wires)} {nq} {q} 0 {kind} {options}".rstrip())

    def flip(self, d: str, clock: str, q: str, nq: str = "0", clear: str = "0") -> None:
        self.gate("DFLOP", f"{d} 0 {clock} 0 {clear}", q, nq)

    def input(self, pin: str, q: str = "0", nq: str = "0", com: str = "gnd") -> None:
        """A logic input for 3.3 V and 5 V signals."""
        self.add(f"Ri{pin} {pin} {com} 1G")
        if self.relative:
            self.add(f"Bl{pin} x{pin} 0 V=V({pin},{com})/max(V(vcc,{com}),1)")
            self.gate("SCHMITT", f"x{pin} 0", q, nq, "Vt=0.45 Vh=0.05 Td=2n")
            return
        self.gate("SCHMITT", f"{pin} {com}", q, nq, "Vt=1.4 Vh=0.2 Td=2n")

    def counter(self, clock: str, clear: str, bits: int, q: str = "c") -> None:
        """V(q) is the number of rising edges of the clock since clear."""
        for k in range(bits):
            self.flip(f"n{q}{k}", clock if k == 0 else f"n{q}{k - 1}", f"{q}{k}", f"n{q}{k}", clear)
        self.add(f"B{q} {q} 0 V=" + "+".join(f"{2**k}*V({q}{k})" for k in range(bits)))

    def hold(self, node: str, value: str, follow: str) -> None:
        """Follows the value while a signal is high, and keeps it while that is low."""
        self.add(f"Bh{node} {node} 0 I=10*V({follow})*(V({node})-({value}))", f"Ch{node} {node} 0 100n",
                 f"Rh{node} {node} 0 1T")

    def drive(self, pin: str, value: str, enable: str = "1", supply: str = "vcc", com: str = "gnd",
              ohms: int = 100) -> None:
        """An output between the supplies, open while enable is 0."""
        self.add(f"Bo{pin} {pin} {com} I=({enable})*(V({pin},{com})-({value})*V({supply},{com}))/{ohms}",
                 f"Ro{pin} {pin} {com} 1G")

    def text(self) -> str:
        return "\n".join([*self.lines, ".ends", ""])


def code(node: str, bits: int) -> str:
    """0..1 as the nearest step, a quarter of a step higher, so that floor() is certain."""
    steps = 2**bits
    return f"(min(max(floor(V({node})*{steps}+0.5),0),{steps - 1})+0.25)/{steps}"


def bit(word: str, place: str) -> str:
    """A bit of a number from 0 to 1, place 0 is the highest one."""
    return f"(floor({word}*pow(2,{place}+1))-2*floor({word}*pow(2,{place})))"


def step(value: str) -> str:
    return f"u({value})"


def serial_adc(name: str, pins: str, bits: int, *, msb: int, held: int, end: int, delay: str, amps: str,
               span: str = "V(ref,gnd)", low: str = "gnd", again: bool = False, channels: int = 0,
               start: bool = False, frame: bool = False, relative: bool = False) -> str:
    """An ADC with a clock and one data output.

    The highest bit appears at the falling clock edge number msb after the chip select. The input
    is held from edge number held on, 0 is the chip select
    itself. After edge number end the output is open.
    again: the bits follow once more, the lowest first. frame: a frame of 16 clocks after the other.
    start: the counting starts with a start bit at DIN, as at the MCP3008.
    """
    m = Model(name, pins)
    m.relative = relative
    m.input("cs", "off", "on")
    m.input("clk", "ck", "nck")
    if frame:                   # a chip select while the clock is low counts as its first edge
        m.gate("OR", "ck off", nq="fall", options="Td=10n")
        m.counter("fall", "off", 4)
        m.add("Vopen open 0 0")
    else:
        clear = "off"
        if start:
            m.input("din", "di")
            m.gate("OR", "di st", "sd")
            m.flip("sd", "ck", "st", "nst", "off")
            clear = "nst"
        m.gate("SCHMITT", "c", "open", "more", f"Vt={end - 0.5} Vh=0.1")
        m.gate("AND", "nck more", "fall")
        m.counter("fall", clear, 5 if end < 32 else 6)
    if channels:
        if not start:
            m.input("din", "di")
        first = 2 if start else 3
        if frame:               # the new channel counts from the next frame on
            m.add(f"Bnew new 0 V=V(ck)*{step('0.5-abs(V(c)-8)')}")
        for k, wire in enumerate(("a2", "a1", "a0")):
            m.add(f"Bw{wire} w{wire} 0 V=V(ck)*{step(f'0.5-abs(V(c)-{first + k})')}")
            m.flip("di", f"w{wire}", f"n{wire}" if frame else wire)
            if frame:
                m.flip(f"n{wire}", "new", wire)
        m.add({8: "Ba a 0 V=4*V(a2)+2*V(a1)+V(a0)", 4: "Ba a 0 V=2*V(a1)+V(a0)"}.get(
            channels, "Ba a 0 V=V(a0)"))
        m.add(*(f"Rin{k} in{k} gnd 1G" for k in range(channels)))
        chosen = "+".join(f"V(in{k},gnd)*{step(f'0.5-abs(V(a)-{k})')}" for k in range(channels))
        if start:               # single, or the difference to the other one of the pair
            m.add(f"Bws ws 0 V=V(ck)*{step('0.5-abs(V(c)-1)')}")
            m.flip("di", "ws", "sgl")
            other = "+".join(f"V(in{k ^ 1},gnd)*{step(f'0.5-abs(V(a)-{k})')}" for k in range(channels))
            chosen = f"{chosen}-(1-V(sgl))*({other})"
        m.add(f"Bx x 0 V={chosen}")
        signal = "V(x)"
    else:
        m.add(f"Rin in {low} 1G")
        signal = f"V(in,{low})"
    if held:
        m.gate("SCHMITT", "c", nq="follow", options=f"Vt={held - 0.5} Vh=0.1")
    else:
        m.add("Rf off follow 1")
    m.hold("h", f"min(max({signal}/max({span},1m),-1),2)", "follow")
    m.add(f"Bk k 0 V={code('h', bits)}")
    place = f"(V(c)-{msb})"
    last = msb + bits
    if again:
        place, last = f"({bits - 1}-abs(V(c)-{msb + bits - 1}))", msb + 2 * bits - 1
    m.add(f"Bd d 0 V={step(f'V(c)-{msb - 0.5}')}*{step(f'{last - 0.5}-V(c)')}"
          f"*{bit('V(k)', f'max({place},0)')}", "Rd d e 1k", "Cd e 0 5p")
    m.gate("BUF", "e", "q", options=f"Ref=0.5 Td={delay} Trise=5n")
    if msb > 1 and not frame and held:
        # open until the zero in front of the highest bit
        m.add(f"Bz z 0 V=V(on)*(1-V(open))*{step(f'V(c)-{msb - 1.5}')}")
    else:
        m.add("Bz z 0 V=V(on)*(1-V(open))")
    m.drive("dout", "V(q)", "V(z)")
    m.add(f"Bq vcc gnd I={amps}*tanh(max(V(vcc,gnd),0))")
    if span.startswith("V(ref"):
        m.add("Rref ref gnd 1Meg")
    return m.text()


def shifted(m: Model, frame: int, count: bool, rising: bool, load: str, bits: int) -> None:
    """A shift register r0 (last bit) to rN and its copy l0 to lN, loaded once a frame is complete."""
    m.input("cs", "off", "on")
    m.input("clk", "ck", "nck")
    m.input("din", "di")
    edge = "ck" if rising else "nck"
    if count:
        m.gate("SCHMITT", "c", "full", "more", f"Vt={frame - 0.5} Vh=0.1")
        # without the chip select, which would make an edge of its own while the clock rests
        m.gate("AND", f"{edge} more", "sh")
        m.counter("sh", "off", 5)
    else:
        m.gate("AND", f"{edge} on", "sh")
    for k in range(bits):
        m.flip("di" if k == 0 else f"r{k - 1}", "sh", f"r{k}")
    m.gate("BUF", load, "ld", options="Td=20n")
    for k in range(bits):
        m.flip(f"r{k}", "ld", f"l{k}")


def weighted(bits: int, skip: int = 0, q: str = "l") -> str:
    return "+".join(f"{2.0**k / 2**bits!r}*V({q}{k + skip})" for k in range(bits))


def amplifier(m: Model, target: str, tau: str, rate: str, off: str = "0", supply: str = "vcc",
              amps: str = "20m") -> None:
    """The output of a DAC: settles, no faster than its slew rate, between the supplies."""
    m.add(f"Bv v 0 V={target}",
          f"By 0 y I=1u*{rate}*tanh((V(v)-V(y))/({rate}*{tau}))", "Cy y 0 1u", "Ry y 0 1T",
          f"Bi i 0 V={amps}*tanh((min(max(V(y),0),max(V({supply},gnd)-1m,0))-V(out,gnd))/({amps}*1))",
          f"Bso {supply} out I=(1-({off}))*max(V(i),0)", f"Bsi out gnd I=(1-({off}))*max(-V(i),0)",
          "Rout out gnd 10Meg")


def serial_dac(name: str, bits: int, *, pins: str = "cs clk din vcc gnd out", frame: int = 16,
               skip: int = 0, rising: bool = False, at_end: bool = True, span: str = "V(vcc,gnd)",
               power: int | None = None, settle: str = "8u", rate: str = "1Meg", amps: str = "150u",
               gain_bit: int | None = None, on_bit: int | None = None, relative: bool = False) -> str:
    """A DAC with a voltage output. at_end: updates with the last clock, not with the chip select.

    skip: bits behind the lowest one. power: where the two bits for switching off start.
    """
    m = Model(name, pins)
    m.relative = relative
    used = max([bits + skip, *(b + 2 for b in (power,) if b is not None),
                *(b + 1 for b in (gain_bit, on_bit) if b is not None)])
    m_load = "full" if at_end else "off"
    shifted(m, frame, at_end, rising, m_load, used)
    value = f"({weighted(bits, skip)})*{span}"
    if gain_bit is not None:
        value += f"*(2-V(l{gain_bit}))"
    off = "0"
    if power is not None:
        off = f"min(V(l{power})+V(l{power + 1}),1)"
        m.add(f"Bpd out gnd I=V(out,gnd)*(V(l{power})*(1-V(l{power + 1}))/1k"
              f"+V(l{power + 1})*(1-V(l{power}))/100k)")
    if on_bit is not None:
        off = f"(1-V(l{on_bit}))"
    # settled to half a step after the given time
    amplifier(m, value, f"({settle}/{0.6931 * (bits + 1):.4g})", rate, off)
    m.add(f"Bq vcc gnd I={amps}*tanh(max(V(vcc,gnd),0))")
    if "ref" in pins.split():
        m.add("Rref ref gnd 1Meg")
    return m.text()


def current_dac(m: Model, ohms: str, node: str = "V(code)") -> None:
    """The ladder of a multiplying DAC: the reference drives OUT1, and the rest of it ground."""
    m.add(f"B1 ref out1 I={node}*V(ref,out1)/{ohms}", f"B2 ref gnd I=(1-{node})*V(ref,gnd)/{ohms}",
          f"Rfb rfb out1 {ohms}", "Rz out1 gnd 1G", "C1 out1 gnd 20p")


def dac7811() -> str:
    m = Model("DAC7811", "cs clk din vcc gnd ref rfb out1")
    m.add("Bok ok 0 V=V(full)*V(r12)*(1-V(r13))*(1-V(r14))*(1-V(r15))", "Rok ok okf 1k", "Cok okf 0 5p")
    shifted(m, 16, True, False, "okf", 16)
    m.add(f"Bcode co 0 V={weighted(12)}", "Rco co code 1k", "Cco code 0 20p", "Bq vcc gnd "
    "I=0.8u*tanh(V(vcc,gnd))")
    current_dac(m, "10k")
    return m.text()


def dac8811() -> str:
    m = Model("DAC8811", "cs clk din vcc gnd ref rfb out1")
    shifted(m, 16, False, True, "off", 16)
    m.add(f"Bcode co 0 V={weighted(16)}", "Rco co code 1k", "Cco code 0 40p", "Bq vcc gnd "
    "I=1u*tanh(V(vcc,gnd))")
    current_dac(m, "5k")
    return m.text()


def dac7611() -> str:
    """The register is loaded while LD is low, whatever CS does."""
    m = Model("DAC7611", "cs clk din ld clr vcc gnd out")
    m.input("cs", "off", "on")
    m.input("clk", "ck")
    m.input("din", "di")
    m.input("ld", nq="lo")
    m.input("clr", nq="cl")
    m.gate("AND", "ck on", "sh")
    for k in range(12):
        m.flip("di" if k == 0 else f"r{k - 1}", "sh", f"r{k}")
    # follows the shift register as long as LD is low
    m.add("Bne ne 0 V=" + "+".join(f"abs(V(r{k})-V(l{k}))" for k in range(12)))
    m.gate("BUF", "lo", "ld1", options="Td=20n")
    m.add("Bup up 0 V=V(ld1)*u(V(ne)-0.5)", "Rup up upf 1k", "Cup upf 0 10p")
    for k in range(12):
        m.flip(f"r{k}", "upf", f"l{k}", clear="cl")
    amplifier(m, f"({weighted(12)})*4.096", "(7u/9)", "1Meg")
    m.add("Bq vcc gnd I=1m*tanh(max(V(vcc,gnd),0))")
    return m.text()


def dac7524(name: str = "TLC7524") -> str:
    pins = " ".join(f"d{k}" for k in range(7, -1, -1))
    m = Model(name, f"{pins} cs wr vcc gnd ref rfb out1 out2")
    for k in range(8):
        m.input(f"d{k}", f"b{k}")
    m.input("cs", nq="ncs")
    m.input("wr", nq="nwr")
    m.gate("AND", "ncs nwr", "open")
    m.hold("h", weighted(8, q="b"), "open")
    m.add("Rco h co 1k", "Cco co 0 15p", "Bcode code 0 V=V(co)")
    m.add("B1 ref out1 I=V(code)*V(ref,out1)/10k", "B2 ref out2 I=(1-V(code))*V(ref,out2)/10k",
          "Rfb rfb out1 10k", "Rz out1 gnd 1G", "Ry out2 gnd 1G", "C1 out1 gnd 30p", "C2 out2 gnd 30p")
    m.add("Bq vcc gnd I=1m*tanh(max(V(vcc,gnd),0))")
    return m.text()


def dac0808() -> str:
    pins = " ".join(f"a{k}" for k in range(1, 9))
    m = Model("DAC0808", f"{pins} refp refm vcc vee gnd io")
    for k in range(8):
        m.input(f"a{8 - k}", f"b{k}")
    m.add("Rr refp r1 1", "Vr r1 refm 0", f"Bcode co 0 V=({weighted(8, q='b')})*max(I(Vr),0)*1k",
          "Rco co code 1k", "Cco code 0 24p", "Bio io vee I=V(code)*1m*tanh(max(V(io,vee)-0.5,0)*4)",
          "Cio io gnd 5p", "Rio io gnd 10Meg", "Bq vcc vee I=2.3m*tanh(max(V(vcc,vee),0)/2)")
    return m.text()


def parallel_adc(name: str) -> str:
    """ADC0804 and ADC0809: the input is taken at the start, the result comes after Tconv."""
    data = " ".join(f"d{k}" for k in range(8))
    many = name == "ADC0809"
    if many:
        m = Model(name, " ".join(f"in{k}" for k in range(8))
                  + f" a b c ale start eoc oe refp refm vcc gnd {data}", "Tconv=100u")
        for pin in "abc":
            m.input(pin, f"i{pin}")
        m.input("ale", "le")
        for pin in "abc":
            m.flip(f"i{pin}", "le", f"l{pin}")
        m.input("start", "begin", "run")
        m.input("oe", "show")
        m.add("Bad ad 0 V=V(la)+2*V(lb)+4*V(lc)", *(f"Rin{k} in{k} gnd 1G" for k in range(8)), "Rr "
        "refp refm 2.5k")
        signal = "+".join(f"V(in{k},refm)*{step(f'0.5-abs(V(ad)-{k})')}" for k in range(8))
        ratio, amps = f"({signal})/max(V(refp,refm),1m)", "0.3m"
        m.gate("SRFLOP", "begin 0", "seen")          # nothing runs before the first start
        m.gate("AND", "run seen", "s", "ns")
    else:
        m = Model(name, f"cs rd wr intr inp inm refh vcc gnd {data}", "Tconv=108u")
        m.input("cs", nq="ncs")
        m.input("rd", nq="nrd")
        m.input("wr", nq="nwr")
        m.gate("AND", "ncs nwr", "begin", "run")
        m.gate("SRFLOP", "begin 0", "seen")
        m.gate("AND", "run seen", "s", "ns")
        m.gate("AND", "ncs nrd", "show")
        m.add("Ra vcc refh 2.2k", "Rb refh gnd 2.2k", "Rin inp inm 1G", "Rim inm gnd 1G")
        ratio, amps = "V(inp,inm)/max(2*V(refh,gnd),1m)", "1.1m"
    m.add("Bt 0 t I=1n*V(s)*min(max(1.2-V(t),0)*20,1)/{Tconv}-0.1*V(ns)*V(t)", "Ct t 0 1n", "Rt t 0 1T")
    m.gate("SCHMITT", "t", "done", "busy", "Vt=0.95 Vh=0.05")
    m.hold("h", f"min(max({ratio},-1),2)", "ns")
    m.gate("AND", "done s", "take")
    m.hold("k", code("h", 8), "take")
    m.gate("BUF", "show", "en", options="Td=130n")
    for k in range(8):
        m.drive(f"d{k}", bit("V(k)", str(7 - k)), "V(en)")
    if many:
        m.gate("AND", "s busy", nq="ready")
        m.drive("eoc", "V(ready)")
    else:
        # reading or a new start take INTR back, but RD may also stay low all the time
        m.gate("BUF", "show", nq="old", options="Td=400n")
        m.gate("AND", "show old", "read")
        m.gate("OR", "begin read", "res", options="Td=300n")
        m.add("Vone one 0 1")
        # INTR may start the next conversion, so the result has to be there before
        m.gate("BUF", "done", "fin", options="Td=100n")
        m.flip("one", "fin", "ready", "wait", "res")
        m.drive("intr", "V(wait)")
    m.add(f"Bq vcc gnd I={amps}*tanh(max(V(vcc,gnd),0))")
    return m.text()


def parallel(bits: int) -> str:
    """The ideal converters with many pins, as ADC8 and DAC8."""
    data = [f"d{k}" for k in range(bits)]
    m = Model(f"ADC{bits}", f"in ref clk {' '.join(data)}", "VCC=5 Tconv=200n")
    m.add("Rin in 0 1G", "Rref ref 0 1G", "Rclk clk 0 1G")
    m.gate("SCHMITT", "clk", "ck", "nck", "Vt={VCC/2} Vh={VCC/20}")
    m.gate("BUF", "ck", "late", options="Td={Tconv}")
    m.gate("AND", "ck late", "take")
    m.hold("h", "min(max(V(in)/max(V(ref),1u),-1),2)", "nck")
    m.hold("k", f"(min(max(floor(V(h)*{2**bits}),0),{2**bits - 1})+0.25)/{2**bits}", "take")
    for k in range(bits):
        m.add(f"Bd{k} b{k} 0 V={{VCC}}*{bit('V(k)', str(bits - 1 - k))}", f"Rd{k} b{k} d{k} 50")
    adc = m.text()
    m = Model(f"DAC{bits}", f"{' '.join(data)} ref out", "VCC=5 Tset=1u")
    m.add("Rref ref 0 1G")
    for k in range(bits):
        m.add(f"R{k} d{k} 0 100Meg")
        m.gate("SCHMITT", f"d{k}", f"b{k}", options="Vt={VCC/2} Vh={VCC/20} Trise=5n")
    m.add(f"Bs s 0 V=V(ref)*({weighted(bits, q='b')})", "Rs s y 1k",
          f"Cs y 0 {{Tset/{0.6931 * (bits + 1):.4g}/1k}}", "Bo o 0 V=V(y)", "Ro o out 1")
    return adc + "\n" + m.text()


def numbers(bits: int) -> str:
    """Between the wires of a bus and its number as a voltage, only to look at it or to set it."""
    data = [f"d{k}" for k in range(bits)]
    top = 2**bits
    m = Model(f"BITS2NUM{bits}", f"{' '.join(data)} num", "VCC=5 Scale=1 Signed=0")
    for k in range(bits):
        m.add(f"R{k} d{k} 0 100Meg")
        m.gate("SCHMITT", f"d{k}", f"b{k}", options="Vt={VCC/2} Vh={VCC/20} Trise=2n")
    value = "+".join(f"{2**k}*V(b{k})" for k in range(bits))
    m.add(f"Bn n 0 V={{Scale}}*({value}-{{Signed*{top}}}*V(b{bits - 1}))", "Rn n num 1")
    to_number = m.text()
    m = Model(f"NUM2BITS{bits}", f"num {' '.join(data)}", "VCC=5 Scale=1 Signed=0")
    m.add("Rnum num 0 1G",
          f"Bn n 0 V=min(max(floor(V(num)/{{Scale}}+0.5),{{-Signed*{top // 2}}}),"
          f"{{{top - 1}-Signed*{top // 2}}})",
          # a negative number is the one that is 2^bits higher
          f"Bw w 0 V=(V(n)+{top}*u(-0.5-V(n))+0.25)/{top}")
    for k in range(bits):
        m.add(f"Bd{k} x{k} 0 V={bit('V(w)', str(bits - 1 - k))}",
              f"Rd{k} x{k} y{k} 1k", f"Cd{k} y{k} 0 2p")
        m.gate("BUF", f"y{k}", f"d{k}", options="Ref=0.5 Vhigh={VCC} Trise=5n Rout=50")
    return to_number + "\n" + m.text()


def quantizer() -> str:
    m = Model("QUANTIZER", "in out", "Bits=8 Vmin=0 Vmax=5 F=100k")
    m.add("Rin in 0 1G", "Vck ck 0 PULSE(1 0 {0.05/F} {0.001/F} {0.001/F} {0.9/F} {1/F})")
    m.gate("SCHMITT", "ck", "tr", "keep", "Vt=0.5 Vh=0.1")
    m.hold("h", "V(in)", "tr")
    m.hold("g", "V(h)", "keep")
    m.add("Bo o 0 V={Vmin}+({Vmax-Vmin})/{2**Bits}"
          "*min(max(floor((V(g)-{Vmin})/{Vmax-Vmin}*{2**Bits}+0.5),0),"
          "{2**Bits-1})", "Ro o out 1")
    return m.text()


def modulator() -> str:
    """First-order: the charge of the input is balanced by pulses of the reference."""
    m = Model("SDMOD", "in clk ref out", "VCC=5")
    m.add("Rin in 0 1G", "Rref ref 0 1G", "Rclk clk 0 1G", "Bsum e 0 V=max(V(in),0)/max(V(ref),1u)-V(q)")
    m.gate("SCHMITT", "clk", "ck", "nck", "Vt={VCC/2} Vh={VCC/20}")
    m.hold("m", "V(s)+V(e)", "ck")          # the next sum while the clock is high
    m.hold("s", "V(m)", "nck")
    m.gate("SCHMITT", "s", "up", options="Vt=0.5 Vh=0 Td=5n")
    m.flip("up", "ck", "q0")
    m.gate("BUF", "q0", "q1", options="Td=5n")
    m.flip("q1", "nck", "q")
    m.gate("BUF", "q", "out", options="Ref=0.5 Vhigh={VCC} Trise=5n Rout=50")
    return m.text()


def spi_master() -> str:
    """Sends a word again and again, and turns bits of the answer into a voltage."""
    m = Model("SPIMASTER", "cs sck mosi miso data value",
              "Bits=16 Mode=0 F=1Meg Every=50u Word=0 Dbits=12 Dshift=0 Rbits=12 Rshift=0 VCC=3.3 "
              "Start=2u")
    m.add("Vs start 0 PULSE(0 1 {Start} 1n 1n {(Bits+1)/F} {max(ceil(Every*F-1u),Bits+3)/F})",
          "Vc clock 0 PULSE(0 1 {Start+0.4/F} {0.002/F} {0.002/F} {0.498/F} {1/F})")
    m.gate("SCHMITT", "start", "on", "off", "Vt=0.5 Vh=0.1")
    m.gate("SCHMITT", "clock", "ck", options="Vt=0.5 Vh=0.1")
    m.gate("SCHMITT", "c", nq="more", options="Vt={Bits-0.5} Vh=0.1")
    m.gate("AND", "ck on more", "k", "nk")
    m.counter("nk", "off", 5)
    m.hold("h", "min(max(V(data),0),1)", "off")
    m.add("Rdata data 0 1G", "Rmiso miso 0 1Meg",
          "Bw w 0 V=({Word}+{2**Dshift}*min(floor(V(h)*{2**Dbits}+0.5),{2**Dbits-1})+0.25)/{2**Bits}",
          "Bp p 0 V=V(c)-{Mode-2*int(Mode/2)}*(1-V(k))",
          "Bm m 0 V=V(on)*u(V(p)+0.5)*u({Bits-0.5}-V(p))*" + bit("V(w)", "max(V(p),0)"),
          "Rm m m1 1k", "Cm m1 0 5p")
    m.gate("BUF", "m1", "mosi", options="Ref=0.5 Vhigh={VCC} Trise=5n Rout=50")
    m.gate("BUF", "off", "cs", options="Ref=0.5 Vhigh={VCC} Trise=5n Rout=50")
    m.add("Bsck sk 0 V={VCC}*abs(V(k)-{int(Mode/2)})", "Rsck sk sck 50", "Csck sck 0 20p")
    m.gate("SCHMITT", "miso", "di", options="Vt={0.42*VCC} Vh={0.06*VCC}")
    m.add("Bcap cap 0 V=abs(V(k)-{Mode-2*int(Mode/2)})")
    for k in range(24):
        m.flip("di" if k == 0 else f"r{k - 1}", "cap", f"r{k}")
    m.add("Br r 0 V=floor((" + "+".join(f"{2**k}*V(r{k})" for k in range(24)) + "+0.25)/{2**Rshift})")
    m.hold("v", "(V(r)-{2**Rbits}*floor((V(r)+0.25)/{2**Rbits}))/{2**Rbits}", "off")
    m.add("Bval val 0 V=V(v)", "Rval val value 1")
    return m.text()


def models() -> str:
    pair = "in inm ref clk dout cs vcc gnd"
    rail = "in clk dout cs vcc gnd"
    supply = "V(vcc,gnd)"
    eight = " ".join(f"in{k}" for k in range(8))
    parts = [
        serial_adc("ADC0831", pair, 8, msb=2, held=1, end=30, delay="650n", amps="0.9m", low="inm"),
        serial_adc("ADS7816", pair, 12, msb=3, held=2, end=26, delay="80n", amps="380u",
                   low="inm", again=True),
        serial_adc("ADS7822", pair, 12, msb=3, held=2, end=26, delay="100n", amps="200u",
                   low="inm", again=True),
        serial_adc("MCP3201", pair, 12, msb=3, held=2, end=26, delay="100n", amps="300u",
                   low="inm", again=True),
        serial_adc("ADS8320", pair, 16, msb=6, held=5, end=37, delay="30n", amps="900u",
                   low="inm", again=True)]
    for name, bits, delay, amps in (("ADC081S101", 8, "15n", "2m"), ("ADC101S101", 10, "15n", "2m"),
                                    ("ADC121S101", 12, "15n", "2m"), ("ADS7886", 12, "13n", "1.5m")):
        parts.append(serial_adc(name, rail, bits, msb=4, held=0, end=16, delay=delay, amps=amps,
                                span=supply))
    parts += [
        serial_adc("ADC122S021", "in0 in1 clk din dout cs vcc "
        "gnd", 12, msb=5, held=4, end=0, delay="17n",
                   amps="1.6m", span=supply, channels=2, frame=True),
        serial_adc("ADC128S022", f"{eight} clk din dout cs vcc "
        "gnd", 12, msb=5, held=4, end=0, delay="17n",
                   amps="0.4m", span=supply, channels=8, frame=True),
        serial_adc("MCP3008", f"{eight} ref clk din dout cs vcc "
        "gnd", 10, msb=7, held=6, end=26, delay="100n",
                   amps="425u", channels=8, start=True, again=True),
        serial_adc("MCP3208", f"{eight} ref clk din dout cs vcc "
        "gnd", 12, msb=7, held=6, end=30, delay="100n",
                   amps="320u", channels=8, start=True, again=True),
        parallel_adc("ADC0804"), parallel_adc("ADC0809"),
        serial_dac("DAC081S101", 8, skip=4, power=12, settle="3u", amps="175u"),
        serial_dac("DAC101S101", 10, skip=2, power=12, settle="5u", amps="175u"),
        serial_dac("DAC121S101", 12, power=12, settle="8u", amps="175u"),
        serial_dac("DAC7512", 12, power=12, settle="8u", amps="135u"),
        serial_dac("DAC8551", 16, pins="cs clk din vcc gnd ref "
        "out", frame=24, power=16, span="V(ref,gnd)",
                   settle="8u", rate="1.8Meg", amps="160u"),
        serial_dac("DAC8531", 16, pins="cs clk din vcc gnd ref "
        "out", frame=24, power=16, span="V(ref,gnd)",
                   settle="8u", amps="250u"),
        serial_dac("TLC5615", 10, pins="cs clk din vcc gnd ref out", skip=2, rising=True, at_end=False,
                   span="2*V(ref,gnd)", settle="12.5u", rate="0.5Meg", amps="230u"),
        serial_dac("MCP4921", 12, pins="cs clk din vcc gnd ref out", rising=True, at_end=False,
                   span="V(ref,gnd)", settle="4.5u", rate="0.55Meg", amps="175u",
                   gain_bit=13, on_bit=12),
        dac7611(), dac7811(), dac8811(), dac7524(), dac0808(), parallel(10), parallel(12),
        *(numbers(bits) for bits in (4, 8, 10, 12, 16)), quantizer(),
        modulator(), spi_master()]
    return HEADER + "\n".join(parts)


if __name__ == "__main__":
    target = Path(__file__).parents[1] / "src/simplespice/library/converters.lib"
    target.write_text(models(), encoding="utf-8", newline="\n")
    print(target, target.read_text(encoding="utf-8").count(".subckt"))
