"""Writes library/more_converters.lib: ADCs and DACs with other protocols or more channels.

    python tools/make_more_converters.py

It uses the blocks of make_converters.py. The registers of DACs with several outputs are
capacitors that follow the shift register while they are loaded.
"""

from __future__ import annotations

from pathlib import Path

from make_converters import Model, bit, current_dac, serial_adc, serial_dac, step, weighted

HEADER = """* More ADCs and DACs for SimpleSpice.
* Written by tools/make_more_converters.py, do not edit.
*
* The formats of TI's parts are those of the datasheets, those of Microchip and Analog Devices
* are written from memory.
* Without errors: no offset, noise or nonlinearity, only the steps of the real number of bits.
*
"""
RAIL = "in clk dout cs vcc gnd"
PAIR = "in inm ref clk dout cs vcc gnd"
SUPPLY = "V(vcc,gnd)"


def inputs(count: int) -> str:
    return " ".join(f"in{k}" for k in range(count))


def adc(
    name: str,
    pins: str,
    bits: int,
    *,
    msb: int,
    held: int = 0,
    delay: str = "50n",
    amps: str = "1m",
    span: str = "V(ref,gnd)",
    signed: bool = False,
    again: bool = False,
    channels: int = 0,
    start: bool = False,
    address: tuple = (),
    single: int | None = None,
    window: tuple[int, int] | None = None,
    whole: bool = False,
    tests: bool = False,
) -> str:
    """An ADC with a clock and one data output, as serial_adc() with more ways.

    msb: number of the falling clock edge after the chip select (or the start bit) with the
    highest bit, held: the one at which the input is held.
    signed: -REF to REF as two's complement. address: pairs of a clock number and its weight.
    single: clock number of the bit for one input, 0 is the difference to the other one of the pair.
    window: the input is taken between two falling edges, and the result comes in the next frame.
    whole: the same, but the input is taken when the chip select rises.
    tests: the channels after the last one are half of REF, 0 and REF.
    """
    m = Model(name, pins)
    m.input("cs", "off", "on")
    m.input("clk", "ck", "nck")
    clear = "off"
    if start or address:
        m.input("din", "di")
    if start:
        m.gate("OR", "di st", "sd")
        m.flip("sd", "ck", "st", "nst", "off")
        clear = "nst"
    m.gate("SCHMITT", "c", "stop", "more", "Vt=30.5 Vh=0.1")
    m.gate("AND", "nck more", "fall")
    m.counter("fall", clear, 5)
    names = pins.split()
    if channels:
        # a clock edge counts as soon as the number before it is there
        for k, (place, _) in enumerate(address):
            m.add(f"Bw{k} w{k} 0 V=V(ck)*V(on)*{step(f'0.5-abs(V(c)-{place})')}")
            m.flip("di", f"w{k}", f"a{k}")
        m.add(
            "Ba a 0 V=" + "+".join(f"{weight}*V(a{k})" for k, (_, weight) in enumerate(address)),
            *(f"Rin{k} in{k} gnd 1G" for k in range(channels)),
        )
        chosen = "+".join(f"V(in{k},gnd)*{step(f'0.5-abs(V(a)-{k})')}" for k in range(channels))
        if tests:
            chosen += (
                f"+{span}*(0.5*{step(f'0.5-abs(V(a)-{channels})')}"
                f"+{step(f'0.5-abs(V(a)-{channels + 2})')})"
            )
        if single is not None:
            m.add(f"Bws ws 0 V=V(ck)*{step(f'0.5-abs(V(c)-{single})')}")
            m.flip("di", "ws", "sgl", clear="off")
            other = "+".join(f"V(in{k ^ 1},gnd)*{step(f'0.5-abs(V(a)-{k})')}" for k in range(channels))
            chosen = f"{chosen}-(1-V(sgl))*({other})"
        m.add(f"Bx x 0 V={chosen}")
        signal = "V(x)"
    else:
        low = "inm" if "inm" in names else "gnd"
        m.add(f"Rin in {low} 1G", *(["Rim inm gnd 1G"] if low == "inm" else []))
        signal = f"V(in,{low})"
    if whole:
        # the last result is kept before the input is followed again
        m.gate("BUF", "on", "late", options="Td=10n")
        m.gate("AND", "on late", "follow")
    elif window:
        m.add("Vone one 0 1")
        for number, flag in zip(window, ("begun", "done"), strict=True):
            m.gate("SCHMITT", "c", f"g{flag}", options=f"Vt={number - 0.5} Vh=0.1 Td=2n")
            m.flip("one", f"g{flag}", flag, f"n{flag}", "off")
        m.gate("AND", "begun ndone", "follow")
    else:
        m.gate("SCHMITT", "c", nq="follow", options=f"Vt={held - 0.5} Vh=0.1")
    steps = 2**bits
    # of two nodes the second one keeps the value for the next frame
    kept = "k" if whole or window else "h"
    if signed:
        m.hold("h", f"min(max({signal}/max(2*{span},1m),-0.6),0.6)", "follow")
        m.add(f"Bn n 0 V=min(max(floor(V({kept})*{steps}+0.5),{-steps // 2}),{steps // 2 - 1})")
        value = f"(V(n)+{steps}*{step('-0.5-V(n)')}+0.25)/{steps}"
    else:
        m.hold("h", f"min(max({signal}/max({span},1m),-1),2)", "follow")
        value = f"(min(max(floor(V({kept})*{steps}+0.5),0),{steps - 1})+0.25)/{steps}"
    if whole or window:
        m.hold("k", "V(h)", "off")
    m.add(f"Bj j 0 V={value}")
    place, last = f"(V(c)-{msb})", msb + bits
    if again:
        place, last = f"({bits - 1}-abs(V(c)-{msb + bits - 1}))", msb + 2 * bits - 1
    m.add(
        f"Bd d 0 V={step(f'V(c)-{msb - 0.5}')}*{step(f'{last - 0.5}-V(c)')}"
        f"*{bit('V(j)', f'max({place},0)')}",
        "Rd d e 1k",
        "Cd e 0 5p",
    )
    m.gate("BUF", "e", "q", options=f"Ref=0.5 Td={delay} Trise=5n")
    if msb > 1:  # open until the zero in front of the highest bit
        m.add(f"Bz z 0 V=V(on)*{step(f'V(c)-{msb - 1.5}')}")
    else:
        m.add("Rz on z 1")
    m.drive("dout", "V(q)", "V(z)")
    m.add(f"Bq vcc gnd I={amps}*tanh(max(V(vcc,gnd),0))")
    if "ref" in names:
        m.add("Rref ref gnd 1Meg")
    return m.text()


# -- DACs --------------------------------------------------------------------------------
def shift(m: Model, used: int, frame: int | None, rising: bool = False) -> None:
    """The shift register r0 (last bit) and up. V(go) is high when a word is complete: after
    the last clock of a frame, or for a moment after the chip select without a frame."""
    m.input("cs", "off", "on")
    m.input("clk", "ck", "nck")
    m.input("din", "di")
    edge = "ck" if rising else "nck"
    if frame:
        m.gate("SCHMITT", "c", "full", "more", f"Vt={frame - 0.5} Vh=0.1")
        m.gate("AND", f"{edge} more", "sh")
        m.gate("BUF", "off", "idle", options="Td=15n")
        m.counter("sh", "idle", 5)
        # the count ends a little after CS, or the last level of CLK would shift once more
        m.gate("BUF", "full", "done", options="Td=5n")
        m.gate("AND", "done on", "go")
    else:
        m.gate("AND", f"{edge} on", "sh")
        m.gate("BUF", "off", nq="fresh", options="Td=300n")
        m.gate("AND", "off fresh", "go", options="Td=5n")
    for k in range(used):
        m.flip("di" if k == 0 else f"r{k - 1}", "sh", f"r{k}")


def keep(m: Model, node: str, value: str, when: str) -> None:
    """A register: V(node) follows the value while the other expression is 1."""
    m.add(
        f"Bf{node} f{node} 0 V={when}",
        f"Bh{node} {node} 0 I=10*V(f{node})*(V({node})-({value}))",
        f"Ch{node} {node} 0 10n",
        f"Rh{node} {node} 0 1T",
    )


def flag(m: Model, node: str, value: str, when: str) -> None:
    """One bit that is taken over at the start of the other expression."""
    m.add(f"Bd{node} d{node} 0 V={value}", f"Bt{node} t{node} 0 V={when}")
    m.gate("SCHMITT", f"d{node}", f"e{node}", options="Vt=0.5 Vh=0.1")
    m.gate("SCHMITT", f"t{node}", f"u{node}", options="Vt=0.5 Vh=0.1 Td=5n")
    m.flip(f"e{node}", f"u{node}", node)


def either(*terms: str) -> str:
    return f"min({'+'.join(terms)},1)"


def output(m: Model, out: str, target: str, tau: str, rate: str, off: str = "0") -> None:
    """Settles, no faster than its slew rate, between the supplies."""
    m.add(
        f"Bv{out} v{out} 0 V={target}",
        f"By{out} 0 y{out} I=1u*({rate})*tanh((V(v{out})-V(y{out}))/(({rate})*({tau})))",
        f"Cy{out} y{out} 0 1u",
        f"Ry{out} y{out} 0 1T",
        f"Bi{out} i{out} 0 V=20m*tanh((min(max(V(y{out}),0),max(V(vcc,gnd)-1m,0))-V({out},gnd))/20m)",
        f"Bs{out} s{out} 0 V=1-({off})",
        f"Rs{out} s{out} w{out} 1k",
        f"Cs{out} w{out} 0 50p",
        f"Bp{out} vcc {out} I=V(w{out})*max(V(i{out}),0)",
        f"Bm{out} {out} gnd I=V(w{out})*max(-V(i{out}),0)",
        f"Ro{out} {out} gnd 10Meg",
        f"Co{out} {out} gnd 10p",
    )


def settled(time: str, bits: int) -> str:
    """The time constant that leaves half a step after this time."""
    return f"{time}/{0.6931 * (bits + 1):.4g}"


def draw(m: Model, amps: str) -> None:
    m.add(f"Bq vcc gnd I={amps}*tanh(max(V(vcc,gnd),0))")


def is_word(node: str, number: int) -> str:
    return step(f"0.5-abs(V({node})-{number})")


def micropower(name: str, bits: int, count: int, settle: str, amps: str) -> str:
    """DACxx2S085 and DACxx4S085: A1 A0 OP1 OP0 and 12 bits."""
    outs = [f"out{x}" for x in "abcd"[:count]]
    m = Model(name, f"cs clk din vcc gnd ref {' '.join(outs)}")
    shift(m, 16, 16)
    m.add(
        f"Bw w 0 V={weighted(bits, 12 - bits, 'r')}",
        "Ba a 0 V=2*V(r15)+V(r14)",
        "Bop op 0 V=2*V(r13)+V(r12)",
    )
    for k in range(len(outs)):
        keep(m, f"b{k}", "V(w)", f"V(go)*{either(is_word('op', 2), '(1-V(r13))*' + is_word('a', k))}")
        keep(m, f"o{k}", f"V(b{k})", f"V(go)*{either(is_word('op', 1), is_word('op', 2))}")
    flag(m, "pd", "V(r13)*V(r12)", "V(go)")
    for k, out in enumerate(outs):
        output(m, out, f"V(o{k})*V(ref,gnd)", settled(settle, bits), "1Meg", "V(pd)")
    draw(m, amps)
    m.add("Rref ref gnd 30k")
    return m.text()


def octal(name: str, bits: int, settle: str) -> str:
    """DACxx8S085: a command in the highest four bits."""
    outs = [f"out{x}" for x in "abcdefgh"]
    m = Model(name, f"cs clk din vcc gnd ref1 ref2 {' '.join(outs)}")
    shift(m, 16, 16)
    m.add(f"Bw w 0 V={weighted(bits, 12 - bits, 'r')}", "Bcm cm 0 V=8*V(r15)+4*V(r14)+2*V(r13)+V(r12)")
    flag(m, "wtm", "V(r12)", f"V(go)*{either(is_word('cm', 8), is_word('cm', 9))}")
    for k, out in enumerate(outs):
        write = [is_word("cm", k), is_word("cm", 12)] + ([is_word("cm", 11)] if k == 0 else [])
        update = [
            f"{is_word('cm', k)}*V(wtm)",
            f"{is_word('cm', 10)}*V(r{k})",
            is_word("cm", 11),
            is_word("cm", 12),
        ]
        keep(m, f"b{k}", "V(w)", f"V(go)*{either(*write)}")
        keep(m, f"o{k}", f"V(b{k})", f"V(go)*{either(*update)}")
        output(m, out, f"V(o{k})*V(ref{1 + k // 4},gnd)", settled(settle, bits), "1Meg")
    draw(m, "560u")
    m.add("Rref1 ref1 gnd 30k", "Rref2 ref2 gnd 30k")
    return m.text()


def doubled(
    name: str,
    bits: int,
    *,
    two: bool,
    inner: bool,
    slow: tuple[str, str, str],
    fast: tuple[str, str, str],
) -> str:
    """The TLV56xx: OUT = 2 REF code, with the bits R1 SPD PWR R0 in front.

    slow and fast: settling time, slew rate and supply current.
    """
    outs = ["outa", "outb"] if two else ["out"]
    m = Model(name, f"cs clk din vcc gnd ref {' '.join(outs)}")
    shift(m, 16, 16)
    chosen = "2*V(r15)+V(r12)" if two or inner else "0"
    m.add(f"Bw w 0 V={weighted(bits, 12 - bits, 'r')}", f"Bcm cm 0 V={chosen}")
    flag(m, "spd", "V(r14)", "V(go)")
    flag(m, "pd", "V(r13)", "V(go)")
    if two:
        keep(m, "buf", "V(w)", f"V(go)*{either(is_word('cm', 0), is_word('cm', 1))}")
        keep(m, "o0", "V(w)", f"V(go)*{is_word('cm', 2)}")
        keep(m, "o1", "V(buf)", f"V(go)*{either(is_word('cm', 0), is_word('cm', 2))}")
    else:
        keep(m, "o0", "V(w)", f"V(go)*{is_word('cm', 0)}")
    if inner:
        for k in (0, 1):
            flag(m, f"ref{k}", f"V(r{k})", f"V(go)*{is_word('cm', 3)}")
        # the pin becomes the output of the reference
        m.add(
            "Bvi vi 0 V=1.024*V(ref0)*(1-V(ref1))+2.048*V(ref1)*(1-V(ref0))",
            "Bri ref gnd I=(V(ref,gnd)-V(vi))*min(V(vi)*1000,1)",
        )
    # the settling time is that of 4 V and includes the time with the slew rate
    rest = [
        max(float(time[:-1]) - 4 / float(rate[:-3]), float(time[:-1]) / 4)
        for time, rate, _ in (slow, fast)
    ]
    tau = f"(1-V(spd))*{settled(f'{rest[0]:.3g}u', bits)}+V(spd)*{settled(f'{rest[1]:.3g}u', bits)}"
    rate = f"(1-V(spd))*{slow[1]}+V(spd)*{fast[1]}"
    for k, out in enumerate(outs):
        output(m, out, f"2*V(o{k})*V(ref,gnd)", tau, rate, "V(pd)")
    m.add(
        f"Bq vcc gnd I=(1-V(pd))*((1-V(spd))*{slow[2]}+V(spd)*{fast[2]})*tanh(max(V(vcc,gnd),0))",
        "Rref ref gnd 10Meg",
    )
    return m.text()


def microchip(name: str, bits: int, inner: bool) -> str:
    """MCP49x2 and MCP48x2: bit 15 chooses B, 13 a gain of 1 and not 2, 12 switches on."""
    m = Model(
        name,
        "cs clk din ldac vcc gnd outa outb" if inner else "cs clk din ldac vcc gnd refa refb outa outb",
    )
    shift(m, 16, None, True)
    m.input("ldac", nq="lo")
    m.add(f"Bw w 0 V=({weighted(bits, 12 - bits, 'r')})*(2-V(r13))")
    for k, x in enumerate("ab"):
        chosen = f"V(go)*{'V(r15)' if k else '(1-V(r15))'}"
        keep(m, f"b{k}", "V(w)", chosen)
        flag(m, f"on{k}", "V(r12)", chosen)
        keep(m, f"o{k}", f"V(b{k})", "V(lo)")
        output(
            m,
            f"out{x}",
            f"V(o{k})*" + ("2.048" if inner else f"V(ref{x},gnd)"),
            settled("4.5u", bits),
            "0.55Meg",
            f"(1-V(on{k}))",
        )
        if not inner:
            m.add(f"Rref{x} ref{x} gnd 165k")
    draw(m, "415u" if inner else "350u")
    return m.text()


def precise(name: str, count: int, rate: str, amps: str) -> str:
    """DAC8532, DAC8552 and DAC8554: 24 bits, a store and a load command for each output."""
    outs = [f"out{x}" for x in "abcd"[:count]]
    m = Model(name, f"cs clk din vcc gnd ref {' '.join(outs)}")
    shift(m, 24, 24)
    m.add(f"Bw w 0 V={weighted(16, 0, 'r')}")
    if count == 4:
        m.add(
            "Ba a 0 V=2*V(r18)+V(r17)",
            "Bcm cm 0 V=2*V(r21)+V(r20)",
            "Bme me 0 V=V(go)*(1-V(r23))*(1-V(r22))",
        )
    for k, out in enumerate(outs):
        if count == 2:
            write = f"V(go)*{'V(r18)' if k else '(1-V(r18))'}"
            load, off = f"V(go)*V(r{20 + k})", either("V(r17)", "V(r16)")
        else:
            this, every = is_word("a", k), is_word("cm", 3)
            write = f"V(me)*{either(f'(1-{every})*{this}', f'{every}*V(r18)')}"
            load, off = f"V(me)*{either(is_word('cm', 1) + '*' + this, 'V(r21)')}", "V(r16)"
        keep(m, f"b{k}", "V(w)", write)
        keep(m, f"o{k}", f"V(b{k})", load)
        flag(m, f"p{k}", off, write)
        m.add(f"Bl{k} l{k} 0 V={load}")
        m.gate("SCHMITT", f"l{k}", f"m{k}", options="Vt=0.5 Vh=0.1 Td=20n")
        m.flip(f"p{k}", f"m{k}", f"pd{k}")
        output(m, out, f"V(o{k})*V(ref,gnd)", settled("8u", 16), rate, f"V(pd{k})")
    draw(m, amps)
    m.add("Rref ref gnd 100k")
    return m.text()


def dac7552() -> str:
    """LDB, LDA, the other channel, power-down and 12 bits."""
    m = Model("DAC7552", "cs clk din vcc gnd refa refb outa outb")
    shift(m, 16, 16)
    m.add(
        f"Bw w 0 V={weighted(12, 0, 'r')}", "Bcm cm 0 V=2*V(r15)+V(r14)", "Bme me 0 V=V(go)*(1-V(r12))"
    )
    both, x = is_word("cm", 3), "V(r13)"
    for k, name in enumerate("ab"):
        own, other = is_word("cm", 1 + k), is_word("cm", 2 - k)
        store = f"{is_word('cm', 0)}*{x if k else f'(1-{x})'}"
        keep(m, f"b{k}", "V(w)", f"V(me)*{either(store, own, f'{both}*(1-{x})')}")
        keep(m, f"o{k}", f"V(b{k})", f"V(me)*{either(own, f'{other}*{x}', both)}")
        flag(m, f"pd{k}", "V(r12)", f"V(go)*{either(f'1-{other}', x)}")
        output(m, f"out{name}", f"V(o{k})*V(ref{name},gnd)", settled("5u", 12), "1.8Meg", f"V(pd{k})")
        m.add(f"Rref{name} ref{name} gnd 100k")
    draw(m, "280u")
    return m.text()


def controlled(name: str, bits: int) -> str:
    """AD5426, AD5432 and AD5443: as the DAC7811, the number starts at bit 11."""
    m = Model(name, "cs clk din vcc gnd ref rfb out1")
    shift(m, 16, 16)
    keep(m, "k", weighted(bits, 12 - bits, "r"), "V(go)*V(r12)*(1-V(r13))*(1-V(r14))*(1-V(r15))")
    m.add("Rco k co 1k", "Cco co 0 20p", "Bcode code 0 V=V(co)", "Bq vcc gnd I=0.8u*tanh(V(vcc,gnd))")
    current_dac(m, "10k")
    return m.text()


def dac8801() -> str:
    m = Model("DAC8801", "cs clk din vcc gnd ref rfb out1")
    shift(m, 14, None, True)
    keep(m, "k", weighted(14, 0, "r"), "V(go)")
    m.add("Rco k co 1k", "Cco co 0 40p", "Bcode code 0 V=V(co)", "Bq vcc gnd I=1u*tanh(V(vcc,gnd))")
    current_dac(m, "5k")
    return m.text()


def bare(name: str, bits: int, start: str = "0") -> str:
    """DAC8830 and AD5541A: the ladder is connected to the output without an amplifier."""
    m = Model(name, "cs clk din vcc gnd ref out")
    shift(m, bits, None, True)
    # the register is kept as the difference to its value at the start
    keep(m, "k", f"{weighted(bits, 0, 'r')}-{start}", "V(go)")
    m.add(
        f"Bo o gnd V=(V(k)+{start})*V(ref,gnd)",
        "Ro o out 6.25k",
        "Co out gnd 10p",
        "Rref ref gnd 20k",
        "Bq vcc gnd I=5u*tanh(V(vcc,gnd))",
    )
    return m.text()


def loaded(name: str, count: int) -> str:
    """TLC5620, TLV5620 and TLC5628: no chip select, LOAD takes the word over when it falls."""
    outs = [f"out{x}" for x in "abcdefgh"[:count]]
    refs = [f"ref{x}" for x in ("abcd" if count == 4 else "12")]
    m = Model(name, f"clk din load ldac vcc gnd {' '.join(refs)} {' '.join(outs)}")
    m.input("clk", nq="nck")
    m.input("din", "di")
    m.input("load", nq="low")
    m.input("ldac", nq="lo")
    places = 3 if count == 8 else 2
    for k in range(9 + places):
        m.flip("di" if k == 0 else f"r{k - 1}", "nck", f"r{k}")
    m.gate("BUF", "low", nq="fresh", options="Td=300n")
    m.gate("AND", "low fresh", "go", options="Td=5n")
    m.add(
        f"Bw w 0 V=({weighted(8, 0, 'r')})*(1+V(r8))",
        "Ba a 0 V=" + "+".join(f"{2**k}*V(r{9 + k})" for k in range(places)),
    )
    for k, out in enumerate(outs):
        keep(m, f"b{k}", "V(w)", f"V(go)*{is_word('a', k)}")
        keep(m, f"o{k}", f"V(b{k})", "V(lo)")
        output(m, out, f"V(o{k})*V({refs[k if count == 4 else k // 4]},gnd)", settled("7u", 8), "1Meg")
    for ref in refs:
        m.add(f"R{ref} {ref} gnd 10Meg")
    draw(m, "1.5m")
    return m.text()


def parallel_pair(name: str) -> str:
    """TLC7528 and TLC7628: two multiplying DACs at the same 8 inputs."""
    data = [f"d{k}" for k in range(8)]
    m = Model(name, f"{' '.join(data)} sel cs wr vcc gnd refa rfba outa refb rfbb outb")
    for k in range(8):
        m.input(f"d{k}", f"b{k}")
    m.input("sel", "sb", "sa")
    m.input("cs", nq="ncs")
    m.input("wr", nq="nwr")
    for x in "ab":
        m.gate("AND", f"ncs nwr s{x}", f"en{x}")
        keep(m, f"k{x}", weighted(8, q="b"), f"V(en{x})")
        m.add(
            f"Rc{x} k{x} c{x} 1k",
            f"Cc{x} c{x} 0 15p",
            f"B1{x} ref{x} out{x} I=V(c{x})*V(ref{x},out{x})/12k",
            f"B2{x} ref{x} gnd I=(1-V(c{x}))*V(ref{x},gnd)/12k",
            f"Rfb{x} rfb{x} out{x} 12k",
            f"Rz{x} out{x} gnd 1G",
            f"C1{x} out{x} gnd 30p",
        )
    draw(m, "1m")
    return m.text()


def dac7821() -> str:
    """Takes the number when CS rises while R/W is low."""
    m = Model("DAC7821", f"{' '.join(f'd{k}' for k in range(12))} cs rw vcc gnd ref rfb out1 out2")
    for k in range(12):
        m.input(f"d{k}", f"b{k}")
    m.input("cs", nq="ncs")
    m.input("rw", nq="write")
    m.gate("AND", "ncs write", "early", "shut")
    m.gate("BUF", "early", "open", options="Td=10n")
    keep(m, "k", weighted(12, q="b"), "V(open)")
    # the output changes at the end
    keep(m, "o", "V(k)", "V(shut)")
    m.add(
        "Rco o co 1k",
        "Cco co 0 10p",
        "B1 ref out1 I=V(co)*V(ref,out1)/10k",
        "B2 ref out2 I=(1-V(co))*V(ref,out2)/10k",
        "Rfb rfb out1 10k",
        "Rz out1 gnd 1G",
        "Ry out2 gnd 1G",
        "C1 out1 gnd 20p",
        "C2 out2 gnd 20p",
    )
    draw(m, "0.8u")
    return m.text()


def tlv5619() -> str:
    m = Model("TLV5619", f"{' '.join(f'd{k}' for k in range(12))} cs we ldac pd vcc gnd ref out")
    for k in range(12):
        m.input(f"d{k}", f"b{k}")
    m.input("cs", nq="ncs")
    m.input("we", nq="nwe")
    m.input("ldac", nq="lo")
    m.input("pd", nq="sleep")
    m.gate("AND", "ncs nwe", "early", "shut")
    m.gate("BUF", "early", "open", options="Td=10n")
    keep(m, "k", weighted(12, q="b"), "V(open)")
    keep(m, "b", "V(k)", "V(shut)")
    keep(m, "o", "V(b)", "V(lo)")
    output(m, "out", "2*V(o)*V(ref,gnd)", settled("1u", 12), "8Meg", "V(sleep)")
    m.add("Bq vcc gnd I=(1-V(sleep))*1.6m*tanh(max(V(vcc,gnd),0))", "Rref ref gnd 10Meg")
    return m.text()


def dac0800() -> str:
    """Two currents that are together 255/256 of the one into REF+."""
    m = Model("DAC0800", f"{' '.join(f'b{k}' for k in range(1, 9))} refp refm vcc vee gnd io ion")
    for k in range(8):
        m.input(f"b{8 - k}", f"x{k}")
    m.add(
        "Vr refp r1 0",
        "Br r1 vee I=10*max(V(r1,refm),0)",
        "Rr refm gnd 20Meg",
        f"Bw w 0 V={weighted(8, q='x')}",
        "Rw w co 1k",
        "Cw co 0 15p",
    )
    for pin, code in (("io", "V(co)"), ("ion", "(255/256-V(co))")):
        m.add(
            f"B{pin} {pin} vee I={code}*max(I(Vr),0)*tanh(max(V({pin},vee)-2.5,0)*4)",
            f"C{pin} {pin} gnd 5p",
            f"R{pin} {pin} gnd 20Meg",
        )
    m.add("Bq vcc vee I=2.4m*tanh(max(V(vcc,vee),0)/2)", "Bq2 gnd vee I=4m*tanh(max(V(gnd,vee),0)/2)")
    return m.text()


def rails() -> list[str]:
    """The supply is the reference, and the input is taken when CS falls."""
    kinds = [
        (f"ADS78{n}", b, 4, 3, 16, "60n", "280u", True) for n, b in (("66", 12), ("67", 10), ("68", 8))
    ]
    kinds += [
        ("ADS7887", 10, 4, 0, 16, "20n", "1.5m", False),
        ("ADS7888", 8, 4, 0, 16, "20n", "1.5m", False),
        ("ADS7883", 12, 2, 0, 16, "2n", "2.7m", False),
        ("ADS7884", 10, 2, 0, 16, "2n", "3m", False),
        ("ADS7885", 8, 2, 0, 16, "2n", "3m", False),
    ]
    kinds += [(f"ADS704{n}", b, 2, 0, 30, "20n", "230u", True) for n, b in ((0, 8), (1, 10), (2, 12))]
    kinds += [(f"AD746{n}", b, 4, 3, 16, "50n", "300u", True) for n, b in ((6, 12), (7, 10), (8, 8))]
    kinds += [(f"AD727{n}", b, 2, 0, 14, "2n", "3.5m", True) for n, b in ((6, 12), (7, 10), (8, 8))]
    kinds += [
        ("AD7910", 10, 4, 0, 16, "30n", "1.2m", False),
        ("AD7940", 14, 2, 0, 16, "40n", "1m", False),
    ]
    return [
        serial_adc(
            name,
            RAIL,
            bits,
            msb=msb,
            held=held,
            end=end,
            delay=delay,
            amps=amps,
            span=SUPPLY,
            relative=low,
        )
        for name, bits, msb, held, end, delay, amps, low in kinds
    ]


def muxed() -> list[str]:
    """ADCxxxSyyy: frames of 16 clocks, the channel is chosen for the next one."""
    found = []
    for bits in (8, 10, 12):
        for count in (2, 4, 8):
            for speed, amps in (
                ("022" if count == 8 else "021", "1m"),
                ("052" if count == 8 else "051", "1.5m"),
                ("102" if count == 8 else "101", "2.2m"),
            ):
                name = f"ADC{bits:02d}{count}S{speed}"
                if name not in ("ADC122S021", "ADC128S022"):
                    found.append(
                        serial_adc(
                            name,
                            f"{inputs(count)} clk din dout cs vcc gnd",
                            bits,
                            msb=5,
                            held=4,
                            end=0,
                            delay="17n",
                            amps=amps,
                            span=SUPPLY,
                            channels=count,
                            frame=True,
                        )
                    )
    return found


def serials() -> list[str]:
    found = [
        adc(name, PAIR, bits, msb=3, held=2, delay="80n", amps=amps, again=True, signed=signed)
        for name, bits, amps, signed in (
            ("ADS7826", 10, "250u", False),
            ("ADS7827", 8, "250u", False),
            ("ADS7829", 12, "250u", False),
            ("ADS7817", 12, "460u", True),
            ("MCP3001", 10, "400u", False),
            ("LTC1285", 12, "160u", False),
        )
    ]
    found.append(adc("MCP3301", PAIR, 13, msb=3, held=2, delay="100n", amps="300u", signed=True))
    found += [
        adc(name, PAIR, bits, msb=6, held=5, delay=delay, amps=amps, signed=True)
        for name, bits, delay, amps in (
            ("ADS8317", 16, "30n", "1.4m"),
            ("ADS8321", 16, "30n", "1.1m"),
            ("ADS8324", 14, "100n", "1.4m"),
        )
    ]
    # start, SGL, ODD and up to two select bits
    for name, count in (
        ("ADC0832", 2),
        ("TLC0832", 2),
        ("TLV0832", 2),
        ("TLC0834", 4),
        ("TLV0834", 4),
        ("ADC0834", 4),
        ("TLC0838", 8),
        ("TLV0838", 8),
        ("ADC0838", 8),
    ):
        places = {2: ((2, 1),), 4: ((2, 1), (3, 2)), 8: ((2, 1), (3, 4), (4, 2))}[count]
        found.append(
            adc(
                name,
                f"{inputs(count)} {'' if count == 2 else 'ref '}clk din dout cs vcc gnd",
                8,
                msb=len(places) + 3,
                held=len(places) + 2,
                delay="250n",
                amps="0.9m",
                span=SUPPLY if count == 2 else "V(ref,gnd)",
                again=count < 8,
                channels=count,
                start=True,
                address=places,
                single=1,
            )
        )
    found += [
        serial_adc(name, PAIR, 8, msb=2, held=1, end=30, delay="400n", amps="0.6m", low="inm")
        for name in ("TLC0831", "TLV0831")
    ]
    for name, bits in (("MCP3002", 10), ("MCP3202", 12)):
        found.append(
            adc(
                name,
                "in0 in1 clk din dout cs vcc gnd",
                bits,
                msb=5,
                held=4,
                delay="100n",
                amps="400u",
                span=SUPPLY,
                channels=2,
                start=True,
                address=((2, 1),),
                single=1,
            )
        )
    for name, bits in (("MCP3004", 10), ("MCP3204", 12)):
        found.append(
            adc(
                name,
                f"{inputs(4)} ref clk din dout cs vcc gnd",
                bits,
                msb=7,
                held=6,
                delay="100n",
                amps="400u",
                again=bits == 10,
                channels=4,
                start=True,
                address=((3, 2), (4, 1)),
                single=1,
            )
        )
    # a control byte: start, A2, A1, A0, mode, SGL, PD1 and PD0
    for name, bits, count, amps in (
        ("ADS7841", 12, 4, "550u"),
        ("ADS7844", 12, 8, "550u"),
        ("ADS8341", 16, 4, "1.5m"),
        ("ADS8344", 16, 8, "1.5m"),
    ):
        places = ((1, 1), (2, 2)) if count == 4 else ((1, 1), (2, 4), (3, 2))
        found.append(
            adc(
                name,
                f"{inputs(count)} ref clk din dout cs vcc gnd",
                bits,
                msb=9,
                held=8,
                delay="100n",
                amps=amps,
                channels=count,
                start=True,
                address=places,
                single=5,
            )
        )
    for name, amps in (("TLC1549", "0.8m"), ("TLV1549", "0.6m")):
        found.append(
            adc(name, "in ref clk dout cs vcc gnd", 10, msb=0, window=(3, 10), delay="150n", amps=amps)
        )
    four = ((0, 8), (1, 4), (2, 2), (3, 1))
    for name, bits, delay, amps in (
        ("TLC1542", 10, "150n", "0.8m"),
        ("TLC1543", 10, "150n", "0.8m"),
        ("TLV1543", 10, "150n", "0.8m"),
        ("TLC2543", 12, "100n", "1m"),
        ("TLV2543", 12, "150n", "1m"),
    ):
        found.append(
            adc(
                name,
                f"{inputs(11)} ref clk din dout cs vcc gnd",
                bits,
                msb=0,
                window=(4, bits),
                delay=delay,
                amps=amps,
                channels=11,
                address=four,
                tests=True,
            )
        )
    return found


# name, bits, both signs, supply current: takes the input when CONVST rises
FAST = (
    ("ADS8319", 16, False, "3.6m"),
    ("ADS8339", 16, False, "3.5m"),
    ("ADS8318", 16, True, "3.6m"),
    ("ADS8860", 16, False, "1.8m"),
    ("ADS8862", 16, False, "1.4m"),
    ("ADS8864", 16, False, "0.9m"),
    ("ADS8866", 16, False, "0.2m"),
    ("ADS8867", 16, True, "0.2m"),
    ("ADS8881", 18, True, "1.8m"),
    ("ADS8887", 18, True, "0.2m"),
    ("AD7942", 14, False, "0.7m"),
    ("AD7946", 14, False, "3.3m"),
    ("AD7685", 16, False, "0.8m"),
    ("AD7686", 16, False, "3.3m"),
    ("AD7980", 16, False, "2.8m"),
    ("AD7687", 16, True, "0.8m"),
    ("AD7688", 16, True, "3.8m"),
    ("AD7693", 16, True, "3.6m"),
    ("AD7690", 18, True, "3.6m"),
    ("AD7691", 18, True, "1m"),
    ("AD7982", 18, True, "2.8m"),
    ("AD7984", 18, True, "4.2m"),
    ("LTC1860", 12, False, "0.85m"),
    ("LTC1860L", 12, False, "0.45m"),
    ("LTC1864", 16, False, "0.85m"),
    ("LTC1864L", 16, False, "0.45m"),
)


def singles() -> list[str]:
    """DACs with one output."""
    ref, rail = "cs clk din vcc gnd ref out", "cs clk din vcc gnd out"
    reference = "V(ref,gnd)"
    found = [
        serial_dac(
            "DAC8311", 14, pins=rail, power=14, settle="6u", rate="0.7Meg", amps="110u", relative=True
        ),
        serial_dac(
            "DAC8411",
            16,
            pins=rail,
            frame=24,
            skip=6,
            power=22,
            settle="6u",
            rate="0.7Meg",
            amps="110u",
            relative=True,
        ),
        serial_dac("DAC7513", 12, pins=ref, power=12, span=reference, settle="8u", amps="115u"),
        serial_dac(
            "DAC8501", 16, pins=ref, frame=24, power=16, span=reference, settle="8u", amps="250u"
        ),
    ]
    found += [
        serial_dac(
            name, bits, pins=rail, skip=14 - bits, power=14, settle="6u", rate="0.5Meg", amps="75u"
        )
        for name, bits in (("AD5601", 8), ("AD5611", 10), ("AD5621", 12), ("AD5641", 14))
    ]
    found.append(
        serial_dac(
            "AD5662",
            16,
            pins=ref,
            frame=24,
            power=16,
            span=reference,
            settle="8u",
            rate="1.5Meg",
            amps="250u",
        )
    )
    found += [
        serial_dac(
            name,
            bits,
            pins=rail,
            frame=24 if bits == 16 else 16,
            skip=max(14 - bits, 0),
            power=16 if bits == 16 else 14,
            span="5",
            settle="8u",
            rate="1.5Meg",
            amps="550u",
        )
        for name, bits in (("AD5620", 12), ("AD5640", 14), ("AD5660", 16))
    ]
    for bits, last in ((8, "0"), (10, "1")):
        found.append(
            serial_dac(
                f"MCP49{last}1",
                bits,
                pins=ref,
                skip=12 - bits,
                rising=True,
                at_end=False,
                span=reference,
                settle="4.5u",
                rate="0.55Meg",
                amps="175u",
                gain_bit=13,
                on_bit=12,
            )
        )
    for bits, last in ((8, "0"), (10, "1"), (12, "2")):
        found.append(
            serial_dac(
                f"MCP48{last}1",
                bits,
                pins=rail,
                skip=12 - bits,
                rising=True,
                at_end=False,
                span="2.048",
                settle="4.5u",
                rate="0.55Meg",
                amps="330u",
                gain_bit=13,
                on_bit=12,
            )
        )
    return found


def dac8550() -> str:
    """As the DAC8551, but the number has a sign: 0 is half of REF."""
    m = Model("DAC8550", "cs clk din vcc gnd ref out")
    shift(m, 24, 24)
    keep(m, "k", f"{weighted(16, 0, 'r')}-V(r15)", "V(go)")
    flag(m, "pd", either("V(r17)", "V(r16)"), "V(go)")
    output(m, "out", "(V(k)+0.5)*V(ref,gnd)", settled("8u", 16), "1.8Meg", "V(pd)")
    draw(m, "200u")
    m.add("Rref ref gnd 125k")
    return m.text()


def dac8560() -> str:
    """As the DAC8551, REF is the output of the inner reference with 2.5 V."""
    m = Model("DAC8560", "cs clk din vcc gnd ref out")
    shift(m, 24, 24)
    keep(m, "k", weighted(16, 0, "r"), "V(go)")
    flag(m, "pd", either("V(r17)", "V(r16)"), "V(go)")
    output(m, "out", "V(k)*V(ref,gnd)", settled("8u", 16), "1.8Meg", "V(pd)")
    m.add("Bref ref gnd I=V(ref,gnd)-min(2.5,V(vcc,gnd))")
    draw(m, "530u")
    return m.text()


def models() -> str:
    parts = [
        *rails(),
        *muxed(),
        *serials(),
        *(
            adc(name, PAIR, bits, msb=0, whole=True, delay="12n", amps=amps, signed=signed)
            for name, bits, signed, amps in FAST
        ),
        *singles(),
        dac8550(),
        dac8560(),
    ]
    for bits, settle in ((8, "3u"), (10, "4.5u"), (12, "6u")):
        parts += [
            micropower(f"DAC{bits:02d}2S085", bits, 2, settle, "320u"),
            micropower(f"DAC{bits:02d}4S085", bits, 4, settle, "485u"),
            octal(f"DAC{bits:02d}8S085", bits, settle),
        ]
    for name, bits, two, inner, slow, fast in (
        ("TLV5606", 10, False, False, ("9u", "0.5Meg", "0.3m"), ("3u", "3Meg", "0.9m")),
        ("TLV5616", 12, False, False, ("9u", "0.5Meg", "0.3m"), ("3u", "3Meg", "0.9m")),
        ("TLV5623", 8, False, False, ("9u", "0.5Meg", "0.3m"), ("3u", "3Meg", "0.9m")),
        ("TLV5624", 8, False, True, ("3.5u", "1.5Meg", "0.9m"), ("1u", "8Meg", "2.3m")),
        ("TLV5636", 12, False, True, ("3.5u", "1.5Meg", "1.5m"), ("1u", "8Meg", "2.3m")),
        ("TLV5617A", 10, True, False, ("8u", "0.5Meg", "0.6m"), ("2.5u", "3Meg", "1.6m")),
        ("TLV5618A", 12, True, False, ("8u", "0.5Meg", "0.6m"), ("2.5u", "3Meg", "1.8m")),
        ("TLV5625", 8, True, False, ("8u", "0.5Meg", "0.6m"), ("2.5u", "3Meg", "1.8m")),
        ("TLC5618A", 12, True, False, ("12u", "0.5Meg", "0.6m"), ("2.5u", "3Meg", "1.8m")),
        ("TLV5626", 8, True, True, ("3.5u", "1.8Meg", "1.8m"), ("1u", "8Meg", "4.2m")),
        ("TLV5637", 10, True, True, ("3.5u", "1.8Meg", "1.8m"), ("1u", "8Meg", "4.2m")),
        ("TLV5638", 12, True, True, ("3.5u", "1.8Meg", "1.8m"), ("1u", "8Meg", "3.9m")),
    ):
        parts.append(doubled(name, bits, two=two, inner=inner, slow=slow, fast=fast))
    for bits, digit in ((8, 0), (10, 1), (12, 2)):
        parts += [microchip(f"MCP49{digit}2", bits, False), microchip(f"MCP48{digit}2", bits, True)]
    parts += [
        precise("DAC8532", 2, "1Meg", "500u"),
        precise("DAC8552", 2, "1.8Meg", "340u"),
        precise("DAC8554", 4, "1.8Meg", "650u"),
        dac7552(),
        controlled("AD5426", 8),
        controlled("AD5432", 10),
        controlled("AD5443", 12),
        dac8801(),
        bare("DAC8830", 16),
        bare("DAC8832", 16, "0.5"),
        bare("AD5541A", 16),
        bare("AD5551", 14),
        loaded("TLC5620", 4),
        loaded("TLV5620", 4),
        loaded("TLC5628", 8),
        parallel_pair("TLC7528"),
        parallel_pair("TLC7628"),
        dac7821(),
        tlv5619(),
        dac0800(),
    ]
    return HEADER + "\n".join(parts)


if __name__ == "__main__":
    target = Path(__file__).parents[1] / "src/simplespice/library/more_converters.lib"
    target.write_text(models(), encoding="utf-8", newline="\n")
    print(target, target.read_text(encoding="utf-8").count(".subckt"))
