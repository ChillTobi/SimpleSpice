"""The translation of LTspice's logic parts, checked by simulating them."""

import itertools
import math
from pathlib import Path

import numpy as np
import pytest

from simplespice import logic
from simplespice.logic import NetlistError, translate
from simplespice.simulate import simulate

EXAMPLES = Path(logic.__file__).with_name("examples")


def level_at(signal, t):
    """The value of a signal at time t (logic: held, analog: interpolated)."""
    if signal.kind == "logic":
        return signal.y[np.searchsorted(signal.t, t, side="right") - 1]
    return np.interp(t, signal.t, signal.y)


def crossings(signal, level, rising):
    t, y = signal.t, signal.y
    if signal.kind == "logic":
        level = 0.5
    a, b = y[:-1], y[1:]
    hit = np.flatnonzero((a < level) & (b >= level) if rising else (a >= level) & (b < level))
    if signal.kind == "logic":
        return t[hit + 1]
    return t[hit] + (level - a[hit]) / (b[hit] - a[hit]) * (t[hit + 1] - t[hit])


# -- numbers ------------------------------------------------------------------
@pytest.mark.parametrize("text, value", [
    ("10", 10), ("4.7k", 4700), ("1Meg", 1e6), ("1M", 1e-3), ("100nF", 1e-7), ("2.5V", 2.5),
    ("1e-3", 1e-3), (".5u", 5e-7), ("-3", -3)])
def test_number(text, value):
    assert logic.number(text) == pytest.approx(value)


@pytest.mark.parametrize("text", ["", "abc", "{x}", "1..2"])
def test_not_a_number(text):
    with pytest.raises(ValueError):
        logic.number(text)


# -- every gate, every input combination -----------------------------------------
@pytest.mark.parametrize("kind, count, function", [
    ("BUF", 1, any), ("AND", 2, all), ("AND", 3, all), ("AND", 5, all), ("OR", 2, any),
    ("OR", 4, any), ("XOR", 2, lambda v: sum(v) % 2 == 1), ("AND", 1, all)])
def test_truth_table(logic_sim, kind, count, function):
    # input k toggles every 2**k us, so all combinations appear one after another
    sources = [f"V{k} i{k} 0 PULSE(0 5 {2 ** k}u 1n 1n {2 ** k}u {2 ** (k + 1)}u)"
               for k in range(count)]
    pins = [f"i{k}" for k in range(count)] + ["0"] * (5 - count)
    net = "\n".join(["truth table", *sources,
                     f"A1 {' '.join(pins)} nq q 0 {kind} Vhigh=5",
                     "R1 q 0 1k", "R2 nq 0 1k", f".tran {2 ** count}u", ".end"])
    result = simulate(net)
    for i, bits in enumerate(itertools.product([0, 1], repeat=count)):
        bits = bits[::-1]
        t = (i + 0.5) * 1e-6
        expected = 5.0 * bool(function(bits)) * 1000 / 1001        # Rout = 1 ohm, load 1k
        assert level_at(result["V(q)"], t) == pytest.approx(expected, abs=1e-3), bits
        assert level_at(result["V(nq)"], t) == pytest.approx(5000 / 1001 - expected, abs=1e-3)


# -- timing -------------------------------------------------------------------
def test_comparator_switches_at_the_threshold(logic_sim):
    """A slow sine, coarse time steps: the edges must not wait for the next step."""
    f, td, vt, vh = 1e3, 1e-6, 2.5, 0.1
    result = simulate(f"""comparator
V1 in 0 SIN(2.5 2.5 {f})
A1 in 0 0 0 0 0 q 0 SCHMITT Vt={vt} Vh={vh} Vhigh=5 Td={td}
R1 q 0 1k
.tran 20u 10m
.end""")
    lead = math.asin(vh / 2.5) / (2 * math.pi * f)
    rising = np.arange(10) / f + lead + td
    q = result["V(q)"]
    assert crossings(q, 2.5, True) == pytest.approx(rising, abs=60e-9)
    assert crossings(q, 2.5, False) == pytest.approx(rising + 0.5 / f, abs=60e-9)


def test_logic_net_has_the_same_delay_as_a_bridged_one(logic_sim):
    """Leaving the bridge out must not change the timing, also with slow edges."""
    base = """delay
V1 a 0 PULSE(0 5 1u 1n 1n 5u 20u)
A1 a 0 0 0 0 0 mid 0 BUF Vhigh=5 Td=100n Trise=200n Tfall=400n
A2 mid 0 0 0 0 0 q 0 BUF Vhigh=5 Ref=1.5 Td=50n
R1 q 0 1k
{extra}
.tran 10u
.end"""
    pure = simulate(base.format(extra=""))
    bridged = simulate(base.format(extra="R2 mid 0 1Meg"))
    assert pure["mid"].kind == "logic"
    assert bridged["V(mid)"].kind == "voltage"
    for rising in (True, False):
        a, b = (crossings(r["V(q)"], 2.5, rising) for r in (pure, bridged))
        assert len(a) == len(b) == 1
        assert a == pytest.approx(b, abs=5e-9)
    # 1.5 V of the 5 V ramp: 60 ns up, 280 ns down, plus the source and output edges (1 ns)
    assert crossings(pure["V(q)"], 2.5, True) == pytest.approx([1.211e-6], abs=5e-9)
    assert crossings(pure["V(q)"], 2.5, False) == pytest.approx([6.432e-6], abs=5e-9)


# -- flip-flops -----------------------------------------------------------------
def test_dflop_with_preset_and_clear(logic_sim):
    result = simulate("""dflop
V1 d 0 PWL(0 5 5.5u 5 5.51u 0)
V2 clk 0 PULSE(0 5 1u 1n 1n 1u 2u)
V3 clr 0 PULSE(0 5 2.5u 1n 1n 1u 100u)
V4 pre 0 PULSE(0 5 8.5u 1n 1n 1u 100u)
A1 d 0 clk pre clr nq q 0 DFLOP Vhigh=5
R1 q 0 1k
R2 nq 0 1k
.tran 10u
.end""")
    #        start  clk+D=1  clear  clear held  clk+D=1  clk+D=0  preset
    for t, q in ((0.5, 0), (1.5, 1), (2.7, 0), (3.2, 0), (5.2, 1), (7.2, 0), (8.7, 1)):
        assert level_at(result["V(q)"], t * 1e-6) == pytest.approx(5 * q, abs=0.01), t
        assert level_at(result["V(nq)"], t * 1e-6) == pytest.approx(5 - 5 * q, abs=0.01), t


def test_srflop(logic_sim):
    result = simulate("""srflop
V1 s 0 PULSE(0 1 1u 1n 1n 1u 100u)
V2 r 0 PULSE(0 1 4u 1n 1n 1u 100u)
A1 s r 0 0 0 nq q 0 SRFLOP
R1 q 0 1k
.tran 6u
.end""")
    for t, q in ((0.5, 0), (1.5, 1), (3, 1), (4.5, 0), (5.5, 0)):
        assert level_at(result["V(q)"], t * 1e-6) == pytest.approx(q, abs=0.01), t


def test_flop_start_level(logic_sim):
    net = "ic\nV1 s 0 0\nA1 s 0 0 0 0 0 q 0 SRFLOP IC={}\nR1 q 0 1k\n.tran 1u\n.end"
    assert simulate(net.format(1))["V(q)"].y[-1] == pytest.approx(1, abs=0.01)
    assert simulate(net.format(0))["V(q)"].y[-1] == pytest.approx(0, abs=0.01)


# -- nets -----------------------------------------------------------------------
def test_differential_input_and_floating_common(logic_sim):
    """All levels refer to the common terminal, here at 10 V."""
    result = simulate("""floating
V1 com 0 10
V2 a 0 PULSE(11 13 1u 1n 1n 1u 10u)
V3 b 0 12
A1 a b com com com com q com SCHMITT Vt=0 Vh=0.1 Vhigh=5
A2 a com com com com com p com BUF Vhigh=5 Ref=2
R1 q com 1k
R2 p com 1k
.tran 3u
.end""")
    for name in ("V(q)", "V(p)"):
        assert level_at(result[name], 0.5e-6) == pytest.approx(10, abs=0.01)
        assert level_at(result[name], 1.5e-6) == pytest.approx(15, abs=0.01)


def test_subcircuit_used_twice(logic_sim):
    """The step control has to work within every instance."""
    result = simulate("""subcircuit
.subckt cmp in out level=1
A1 in 0 0 0 0 0 mid 0 SCHMITT Vt=1 Vh=0 Vhigh=5 Td=10n
A2 mid 0 0 0 0 0 out 0 BUF Vhigh=5
.ends
V1 a 0 PWL(0 0 1m 5)
V2 b 0 PWL(0 0 1m 2)
X1 a qa cmp
X2 b qb cmp
R1 qa 0 1k
R2 qb 0 1k
.tran 20u 1m
.end""")
    assert crossings(result["V(qa)"], 2.5, True) == pytest.approx([200e-6], abs=60e-9)
    assert crossings(result["V(qb)"], 2.5, True) == pytest.approx([500e-6], abs=60e-9)
    assert result["X1.mid"].kind == "logic"


def test_output_level_below_the_threshold_does_not_switch(logic_sim):
    """A 1 V output into an input with a 2.5 V threshold stays low, as in LTspice."""
    result = simulate("""levels
V1 a 0 PULSE(0 5 1u 1n 1n 1u 10u)
A1 a 0 0 0 0 0 mid 0 BUF Ref=2.5
A2 mid 0 0 0 0 0 q 0 BUF Vhigh=5
R1 q 0 1k
.tran 3u
.end""")
    assert result["V(mid)"].y.max() == pytest.approx(1, abs=0.01)
    assert result["V(q)"].y.max() == pytest.approx(0, abs=0.01)


def test_unknown_level_is_reported(logic_sim):
    """Set and reset together: the level of the flip-flop is not defined."""
    result = simulate("""s and r
V1 s 0 PULSE(0 1 1u 1n 1n 1u 100u)
A1 s s 0 0 0 0 q 0 SRFLOP
A2 q 0 0 0 0 0 p 0 BUF
R1 p 0 1k
.tran 3u
.end""")
    assert any("The logic net q has an unknown level" in w for w in result.warnings)


def test_schmitt_trigger_oscillator(logic_sim):
    """No operating point: starts from zero, with a warning."""
    result = simulate("""oscillator
A1 a 0 0 0 0 b 0 0 SCHMITT Vt=0.5 Vh=0.2
R1 b a 1k
C1 a 0 1u
.tran 10u 20m
.end""")
    assert any("no stable operating point" in w for w in result.warnings)
    period = np.diff(crossings(result["V(b)"], 0.5, True))
    # charging and discharging between 0.3 V and 0.7 V through 1k + Rout
    assert period == pytest.approx(2 * 1.001e-3 * math.log(0.7 / 0.3), rel=1e-3)


def test_ring_oscillator(logic_sim):
    result = simulate("""three inverters, 10 ns each: 60 ns
A1 a 0 0 0 0 b 0 0 BUF Td=10n
A2 b 0 0 0 0 c 0 0 BUF Td=10n
A3 c 0 0 0 0 a 0 0 BUF Td=10n
R1 a 0 1Meg
.tran 1u uic
.end""")
    edges = crossings(result["V(a)"], 0.5, True)
    assert len(edges) > 10
    assert np.diff(edges) == pytest.approx(60e-9, rel=0.1)


@pytest.mark.parametrize("stop", ["1u", "3u", "7u", "0.1m", "0.3m", "1.7m", "10m", "0.7"])
def test_runs_to_the_stop_time(logic_sim, stop):
    result = simulate(f"stop\nV1 s 0 0\nA1 s 0 0 0 0 0 q 0 BUF\nR1 q 0 1k\n.tran {stop}\n.end")
    assert result.tstop == pytest.approx(logic.number(stop), rel=1e-9)


def test_names_keep_their_case(logic_sim):
    result = simulate("case\nVin Net1 0 1\nR1 NET1 0 1k\n.tran 1u\n.end")
    assert [s.name for s in result.signals] == [
        "V(Net1)", "I(R1)", "I(Vin)", "P(Vin)", "P(R1)"]
    assert result["I(vin)"].y[-1] == pytest.approx(-1e-3)


@pytest.mark.parametrize("path", sorted(EXAMPLES.glob("*.net")), ids=lambda p: p.stem)
def test_example_runs_without_warnings(logic_sim, path):
    assert simulate(path.read_text(encoding="utf-8")).warnings == []


def test_example_divider_divides(logic_sim):
    result = simulate((EXAMPLES / "divider.net").read_text(encoding="utf-8"))
    for name, period in (("q0", 20e-6), ("q1", 40e-6), ("q2", 80e-6)):
        assert np.diff(crossings(result[name], 0.5, True)) == pytest.approx(period, rel=1e-3)


def test_example_buck_regulates(logic_sim):
    result = simulate((EXAMPLES / "buck_hysteretic.net").read_text(encoding="utf-8"))
    out = result["V(out)"]
    t = np.linspace(1.2e-3, 2e-3, 5000)
    v = np.interp(t, out.t, out.y)
    assert v.mean() == pytest.approx(3.3, abs=0.05)
    assert np.ptp(v) < 0.2


# -- errors --------------------------------------------------------------------
@pytest.mark.parametrize("body, message", [
    ("A1 a b 0 0 0 0 q 0 NAND", "unknown logic part"),
    ("A1 a 0 0 0 0 q 0 0 INV", "terminal 6"),
    ("A1 a 0 0 0 0 0 q 0 COUNTER cycles=4", "not supported yet"),
    ("A1 a 0 0 0 0 0 q 0 BUF Tau=1u", "Tau=1u.*not supported"),
    ("A1 a 0 0 0 0 0 q 0 BUF Vhigh={x}", "unknown name 'x'"),
    ("A1 a 0 0 0 0 0 q 0 SCHMITT", "needs Vt"),
    ("A1 a b c 0 0 0 q 0 XOR", "two inputs"),
    ("A1 a b 0 0 0 0 q 0 BUF", "no input on terminal 2"),
    ("A1 a 0 0 0 0 0 q 0 DFLOP", "clock"),
    ("A1 0 0 0 0 0 0 q 0 AND", "no input"),
    ("A1 a 0 0 0 0 0 q 0 BUF Vhigh=0", "above Vlow"),
    (".subckt x a\nR1 a 0 1", ".ends is missing"),
    (".ends", "without .subckt"),
    (".control\nrun\n.endc", "not supported"),
    (".tran 1m startup", "startup"),
    (".tran 0", "after the start"),
])
def test_errors_name_the_problem(body, message):
    with pytest.raises(NetlistError, match=message):
        translate(f"title\n{body}\n.end")


def test_error_gives_the_line_number():
    with pytest.raises(NetlistError, match="Line 4"):
        translate("title\n* comment\nR1 a 0\nA1 a 0 0 0\n+ 0 0 q 0 NAND\n.end")


@pytest.mark.parametrize("written, expected", [
    (".tran 10m", ".tran 1e-05 0.01"), (".tran 0 10m 5m", ".tran 5e-06 0.01 0.005"),
    (".tran 1u 1m uic", ".tran 1e-06 0.001 uic")])
def test_tran(written, expected):
    work = translate(f"title\nV1 a 0 1\n{written}\n.end")
    assert expected in work.netlist.splitlines()


def test_xspice_parts_are_left_alone():
    text = "title\nA1 [a] [b] adc1\n.model adc1 adc_bridge(in_low=1 in_high=2)\nA2 b c buf1\n" \
           ".model buf1 d_buffer\n.tran 1u\n.end"
    work = translate(text)
    assert "A1 [a] [b] adc1" in work.netlist and "A2 b c buf1" in work.netlist


@pytest.mark.parametrize("wave, same", [
    ("PULSE(0 1 0 5u 5u 0 10u)", False), ("PULSE(0 1 0 5u 5u 1u 11u)", True),
    ("pulse 0 1 0 5u 5u 0 10u", False), ("PULSE(0 1 0 1n 1n 5u)", True)])
def test_a_triangle_has_no_endless_pulse(wave, same):
    line = f"V1 a 0 {wave}"
    assert (line in translate(f"t\n{line}\n.end").netlist) == same


def test_a_triangle(logic_sim):
    s = {s.name: s for s in simulate("t\nV1 a 0 PULSE(0 1 0 5u 5u 0 10u)\nR1 a 0 1\n"
                                     ".tran 20u\n.end").signals}["V(a)"]
    assert np.interp([2.5e-6, 5e-6, 7.5e-6, 10e-6, 12.5e-6], s.t, s.y) == pytest.approx(
        [0.5, 1, 0.5, 0, 0.5], abs=0.01)


def test_edge_on_a_coil_without_current(logic_sim):
    """ngspice's own tolerance for charge makes this fail."""
    result = simulate("t\nV1 d 0 PULSE(0 1 0 50u 1n 0 50.001u)\nV2 h 0 0.5\n"
                      "A1 h d 0 0 0 0 q 0 SCHMITT Vt=0 Vh=0 Vhigh=5 Trise=20n\nE1 p 0 q 0 1\n"
                      "L1 p o 1m\nC1 o 0 1u\n.tran 1m\n.end")
    assert result.signals[0].t[-1] == pytest.approx(1e-3)


def test_formulas_in_logic_parts():
    text = translate("""t
.param V={2*W} W=1.65
.subckt G A B Y params: VCC=5
.param t={VCC/2}
A1 A B 0 0 0 Y 0 0 AND Vhigh={VCC} Ref={t}
.ends
.subckt H A Y params: VCC=2
X1 A A Y G VCC={VCC+1}
.ends
X1 a b y G VCC={V}
X2 y b z G VCC=3.3
X3 z q H
.end""").netlist
    assert text.count(".subckt G".lower()) == 2         # one for 3.3 V, one for 3 V
    assert "in_low=1.65 " in text and "in_low=1.5 " in text


@pytest.mark.parametrize("line, problem", [
    ("X1 a b G VCD=3", "no parameter 'vcd'"), ("X1 a b G VCC={Q}", "unknown name 'q'")])
def test_wrong_parameters(line, problem):
    with pytest.raises(NetlistError, match=problem):
        translate(f"t\n.subckt G A Y params: VCC=5\nA1 A 0 0 0 0 0 Y 0 BUF Vhigh={{VCC}}\n.ends\n"
                  f"{line}\n.end")


COILS = ("t\nV1 a 0 SINE(0 10 1k) AC 1\nR1 a b 1\nL1 b 0 10m Rser=.1\nL2 c 0 40m\nR2 c 0 1k\n"
         "L3 d 0 10m\nR3 d 0 1k\n{}\n.end")


@pytest.mark.parametrize("line, second, third", [
    ("K1 L1 L2 1", 2, 0), ("K1 L1 L2 L3 1", 2, 1), ("K1 L1 L2 L3 -.5", 1, 0.5),
    ("K1 L2 L1 {q}\n.param q=0.5", 1, 0)])
def test_coupled_inductors(logic_sim, line, second, third):
    """The voltages follow the root of the inductances, times the coupling factor."""
    if "-.5" in line:
        with pytest.raises(NetlistError, match="do not fit together"):
            translate(COILS.format(line.replace("-.5", "-.6")))
    result = simulate(COILS.format(line + "\n.ac lin 2 1k 2k"))
    size = {name: abs(result[name].y[0]) for name in ("V(b)", "V(c)", "V(d)")}
    assert size["V(c)"] / size["V(b)"] == pytest.approx(second, rel=0.05)
    assert size["V(d)"] / size["V(b)"] == pytest.approx(third, rel=0.05, abs=1e-6)


def test_a_minus_sign_turns_the_winding(logic_sim):
    values = [simulate(COILS.format(f"K1 L1 L2 {k}\n.ac lin 1 1k 1k"))["V(c)"].y[0] for k in (1, -1)]
    assert values[0] == pytest.approx(-values[1])


@pytest.mark.parametrize("line, problem", [
    ("K1 L1 L2 1.2", "at most 1"), ("K1 L1 L2 0", "above 0"), ("K1 L1 0.5", "at least two"),
    ("K1 L1 L1 0.5", "with itself"), ("K1 L1 R1 0.5", "at least two"),
    ("K1 L1 L2 1\nK2 l2 L1 0.5", "coupled twice"),
    ("K1 L1 L2 .99\nK2 L2 L3 .99", "do not fit together")])
def test_wrong_couplings(line, problem):
    with pytest.raises(NetlistError, match=problem):
        translate(COILS.format(line + "\n.tran 1m"))
