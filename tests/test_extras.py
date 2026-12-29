"""Single gates, SiC and GaN, converters, chargers, protection, drivers and signal chips."""

from dataclasses import replace

import numpy as np
import pytest
from test_74hc import check, drive
from test_chips import at, crossings
from test_library import run

from simplespice.library import library

OK = pytest.approx


def rises(signal, level, after=0):
    return next(t for t in crossings(signal, level) if t > after)


def falls(signal, level, after=0):
    return rises(replace(signal, y=-signal.y), -level, after)


def mean(signal, start, end):
    t = np.linspace(start, end, 5001)
    return float(np.interp(t, signal.t, signal.y).mean())


# --- single gates and level shifters

@pytest.mark.parametrize("volts", [1.8, 3.3, 5])
@pytest.mark.parametrize("name, logic", [
    ("00", lambda a, b: not (a and b)), ("02", lambda a, b: not (a or b)),
    ("08", lambda a, b: a and b), ("32", lambda a, b: a or b), ("86", lambda a, b: a != b),
    ("04", lambda a: not a), ("14", lambda a: not a), ("17", lambda a: a)])
def test_single_gate(logic_sim, name, logic, volts):
    pins = "AB"[:logic.__code__.co_argcount]
    steps = [{p: n >> i & 1 for i, p in enumerate(pins)} for n in range(1 << len(pins))]
    check("74LVC1G" + name, steps, [{"Y": int(logic(*s.values()))} for s in steps],
          high=volts, params=f"VCC={volts}")


@pytest.mark.parametrize("name, on", [("125", 0), ("126", 1)])
def test_single_buffer_with_enable(logic_sim, name, on):
    steps = [{"A": a, "OE": oe} for oe in (on, 1 - on) for a in (0, 1)]
    read = drive("74LVC1G" + name, steps, 3.3, "VCC=3.3", "10k", "Vp p 0 3.3\nRp p Y 20k")
    assert [read("Y", i) for i in range(4)] == OK([0, 3.3, 1.1, 1.1], abs=0.05)


def test_single_flip_flop(logic_sim):
    idle = {"PRE": 1, "CLR": 1, "CLK": 0}
    steps = [idle | {"CLR": 0, "D": 1}, idle, {"CLK": 1}, {"D": 0}, {"CLK": 0}, {"CLK": 1}]
    check("74LVC1G74", steps, [{"Q": q, "NQ": 1 - q} for q in (0, 0, 1, 1, 1, 0)], 3.3,
          params="VCC=3.3")


def test_single_gate_is_fast(logic_sim):
    s = run("Va a 0 PULSE(0 3.3 20n 1n 1n 50n 200n)\nX1 a y 74LVC1G04\nC1 y 0 15p\n.tran 100n",
            "74LVC1G04")["v(y)"]
    assert falls(s, 1.65) - 20.5e-9 == OK(2.3e-9, abs=0.5e-9)
    assert rises(s, 1.65, 40e-9) - 71.5e-9 == OK(2.3e-9, abs=0.5e-9)


def test_level_shifters(logic_sim):
    s = run("V1 va 0 1.8\nV2 vb 0 5\nVa a 0 PULSE(0 1.8 20n 1n 1n 50n 100n)\n"
            "X1 va 0 a b va vb SN74LVC1T45\nR1 b 0 10k\nVb b2 0 PULSE(0 5 20n 1n 1n 50n 100n)\n"
            "X2 va 0 a2 b2 0 vb SN74LVC1T45\nR2 a2 0 10k\n.tran 100n", "SN74LVC1T45")
    assert [at(s["v(b)"], t) for t in (15e-9, 60e-9)] == OK([0, 5], abs=0.05)
    assert [at(s["v(a2)"], t) for t in (15e-9, 60e-9)] == OK([0, 1.8], abs=0.05)
    s = run("V1 va 0 1.8\nV2 vb 0 5\nVg g 0 PULSE(0 5 1u 5n 5n 2u 9u)\nS1 a 0 g 0 SW\n"
            ".model SW SW(Vt=2.5 Ron=20)\nX1 va 0 a b va vb TXS0101\nX2 va 0 a2 b2 va vb TXS0101\n"
            "S2 b2 0 g 0 SW\n.tran 5u", "TXS0101")
    for name, high in (("a", 1.8), ("b", 5), ("a2", 1.8), ("b2", 5)):       # both ways
        found = [at(s[f"v({name})"], t) for t in (0.9e-6, 2.5e-6, 4.5e-6)]
        assert found == OK([high, 0, high], abs=0.2), name


# --- SiC and GaN

@pytest.mark.parametrize("name, amps, cold, hot", [
    ("STPSC10H065", 10, 1.56, 1.98), ("FFSP1065A", 10, 1.5, 1.7), ("FFSH2065A", 20, 1.5, 1.7),
    ("FFSH20120A", 20, 1.45, 1.85)])
def test_sic_diode(logic_sim, name, amps, cold, hot):
    """The voltage grows when it gets warm, unlike that of a silicon diode."""
    for celsius, volts in ((25, cold), (150, hot)):
        s = run(f"I1 0 a {amps}\nD1 a 0 {name}\n.temp {celsius}\n.tran 1u", name)
        assert at(s["v(a)"], 1e-6) == OK(volts, abs=0.1)


@pytest.mark.parametrize("name, amps, gate, ohms, charge", [
    ("NTHL045N065SC1", 25, 18, .032, 105e-9), ("NTBG045N065SC1", 25, 18, .031, 105e-9),
    ("NTHL080N120SC1", 20, 20, .080, 56e-9), ("SCT30N120", 20, 20, .080, 105e-9)])
def test_sic_mosfet(logic_sim, name, amps, gate, ohms, charge):
    s = run(f"I1 0 d {amps}\nVg g 0 {gate}\nM1 d g 0 0 {name}\n.tran 1u", name)
    assert at(s["v(d)"], 1e-6) / amps == OK(ohms, rel=0.15)
    s = run(f"V1 v 0 400\nL1 v d 100u ic={amps}\nD1 d v STPSC10H065\nI1 0 g 10m\nM1 d g 0 0 {name}\n"
            "Vg0 g x -5\nS1 x 0 c 0 SX\nVc c 0 PULSE(1 0 100n 1n 1n 1 2)\n"
            f".model SX SW(Vt=.5 Ron=.01 Roff=1G)\n.tran 0 {charge * 130} 0 10n uic",
            name, "STPSC10H065")
    assert (rises(s["v(g)"], gate) - 1e-7) * 10e-3 == OK(charge, rel=0.2)


def test_gan_switch(logic_sim):
    s = run("Vd vdd 0 12\nVi i 0 PULSE(0 5 200n 2n 2n 500n 2u)\nV1 v 0 400\nL1 v d 40u ic=10\n"
            "Dx d v STPSC10H065\nX1 i vdd 0 d LMG3410R070\n.tran 0 1u 0 1n uic", "LMG3410R070",
            "STPSC10H065")["v(d)"]
    assert falls(s, 200) - 201e-9 < 40e-9 and at(s, 600e-9) < 1.3
    assert rises(s, 200, 650e-9) - 703e-9 < 60e-9


# --- regulators and converters

@pytest.mark.parametrize("name, volts, amps, drop", [
    ("TLV1117_1V8", 1.8, .8, 1.15), ("TLV1117_3V3", 3.3, .8, 1.15), ("TLV1117_5V", 5, .8, 1.15),
    ("LP5907_1V8", 1.8, .25, .25), ("LP5907_2V8", 2.8, .25, .25), ("LP5907_3V3", 3.3, .25, .25)])
def test_fixed_regulator(logic_sim, name, volts, amps, drop):
    load = f"X1 i 0 o {name}\nC1 o 0 10u\nI1 o 0 {amps}\n.tran 5m"
    assert at(run(f"V1 i 0 {volts + 2}\n" + load, name)["v(o)"], 5e-3) == OK(volts, rel=0.01)
    low = volts * .98 + .1
    assert low - at(run(f"V1 i 0 {low}\n" + load, name)["v(o)"], 5e-3) == OK(drop, rel=0.1)


@pytest.mark.parametrize("name, sign, top, amps", [
    ("TPS7A4701", 1, 25.7, 1), ("TPS7A4901", 1, 32, .15), ("TPS7A3001", -1, 32.4, .2)])
def test_quiet_regulator(logic_sim, name, sign, top, amps):
    s = run(f"V1 i 0 {7 * sign}\nX1 i 0 o f i {name}\nR1 o f {top}k\nR2 f 0 10k\nC1 o 0 20u\n"
            f"I1 o 0 {sign * amps}\n.tran 5m", name)
    assert at(s["v(o)"], 5e-3) == OK(5 * sign, rel=0.02)


@pytest.mark.parametrize("name, vin, vout, ref, coil, cap, amps, end", [
    ("TPS62130", 12, 3.3, .8, 2.2, 22, 2.5, .2), ("TPS563200", 12, 3.3, .765, 3.3, 44, 2.5, .8),
    ("LMR33630", 24, 5, 1, 8.2, 88, 2.5, 1.2)])
def test_step_down(logic_sim, name, vin, vout, ref, coil, cap, amps, end):
    s = run(f"V1 i 0 {vin}\nX1 i sw 0 f i {name}\nL1 sw o {coil}u\nC1 o 0 {cap}u ic={vout}\n"
            f"R1 o f {(vout / ref - 1) * 10:.4g}k\nR2 f 0 10k\nR3 o 0 {vout / amps}\n"
            f".tran 0 {end}m 0 100n uic".replace("X1 i sw 0 f i", "X1 i sw 0 f en")
            + "\nVe en 0 3", name)
    assert mean(s["v(o)"], .9e-3 * end, 1e-3 * end) == OK(vout, rel=0.02)
    assert s["v(sw)"].y.min() > -0.5            # a second switch instead of a diode


@pytest.mark.parametrize("vin", [2.5, 4.5])
def test_step_up_and_down(logic_sim, vin):
    s = run(f"V1 i 0 {vin}\nX1 i l1 l2 o 0 f i TPS63020\nL1 l1 l2 1u\nC1 o 0 66u\nR1 o f 560k\n"
            "R2 f 0 100k\nR3 o 0 3.3\n.tran 0 1.3m 0 100n uic", "TPS63020")
    assert mean(s["v(o)"], 1.2e-3, 1.3e-3) == OK(3.3, rel=0.02)
    assert s["v(o)"].y.max() < 3.8


@pytest.mark.parametrize("name, net, volts", [
    ("TPS61023", "V1 i 0 3\nL1 i sw 1u\nX1 i sw 0 f i o TPS61023\nC1 o 0 44u ic=5\nR1 o f 74k\n"
     "R3 o 0 5\n", 5),
    ("TPS61088", "V1 i 0 5\nL1 i sw 2.2u\nX1 i sw 0 f c i o TPS61088\nRc c c1 10k\nCc c1 0 10n\n"
     "C1 o 0 66u ic=12\nR1 o f 89.7k\nR3 o 0 4\n", 12)])
def test_step_up(logic_sim, name, net, volts):
    s = run(net + "R2 f 0 10k\n.tran 0 1m 0 100n uic", name)
    assert mean(s["v(o)"], .8e-3, 1e-3) == OK(volts, rel=0.03)


# --- battery charger and protection

@pytest.mark.parametrize("start, amps", [(0.5, .015), (2, .1), (3, .5), (4.2, 0)])
def test_charger(logic_sim, start, amps):
    s = run(f"V1 i 0 5\nX1 i b 0 is c BQ21040\nR1 is 0 1.08k\nR2 i c 10k\nC1 q 0 20m ic={start}\n"
            "Vm b q 0\n.tran 0 5m 0 20u uic", "BQ21040")
    assert at(s["i(vm)"], 5e-3) == OK(amps, rel=0.02, abs=1e-3)
    assert at(s["v(c)"], 5e-3) == OK(0 if amps else 5, abs=0.05)


@pytest.mark.parametrize("name, net", [
    ("LM74700", "X1 s d g 0 s LM74700"), ("LM5050_1", "X1 s d g 0 0 LM5050_1")])
def test_ideal_diode(logic_sim, name, net):
    """Hardly a drop with a load, and no current back when the input falls."""
    s = run("V1 s 0 PWL(0 12 3m 12 3.001m 10)\nV2 b 0 11.5\nR1 b d 0.5\nM1 d g s s IRF540N\n"
            f"{net}\nI1 d 0 PWL(0 2 2.95m 2 2.96m .5)\n.tran 0 4m 0 2u", name, "IRF540N")
    assert 0.02 < at(s["v(s)"], 2.9e-3) - at(s["v(d)"], 2.9e-3) < 0.15
    assert falls(s["v(g)"], 12, 3.0003e-3) - 3.0005e-3 < 1e-6
    assert at(s["v(d)"], 3.9e-3) == OK(11.25, abs=0.02)


@pytest.mark.parametrize("name, net, amps, top", [
    ("TPS25940", "X1 i o 0 i 0 l dv TPS25940\nR1 l 0 44.5k", 2, 16),
    ("TPS25954", "X1 i o 0 i l dv TPS25954\nR1 l 0 1015", 2, 13.55)])
def test_electronic_fuse(logic_sim, name, net, amps, top):
    s = run(f"V1 i 0 PWL(0 0 10u 12 4m 12 4.1m 16)\n{net}\nC1 dv 0 1n\nC2 o 0 47u\nR2 o 0 12\n"
            "R3 o s 2\nS1 s 0 c 0 SX\nVc c 0 PULSE(0 1 2m 1u 1u 1m 1)\n"
            ".model SX SW(Vt=.5 Ron=.01 Roff=1G)\n.tran 0 6m 0 2u", name)["v(o)"]
    assert rises(s, 10.8) - rises(s, 1.2) > 0.2e-3                  # starts slowly
    assert at(s, 1.9e-3) == OK(12, abs=0.1)
    assert at(s, 2.9e-3) * (1 / 2.01 + 1 / 12) == OK(amps, rel=0.25)      # limits an overload
    assert at(s, 5.9e-3) == OK(top, abs=0.1)


# --- LEDs and constant currents

LED = "\n.model LED1 D(Is=1e-18 N=2.2 Rs=.3)\n"


def test_led_current_sink(logic_sim):
    s = run("V1 v 0 5\nV2 a 0 8\nX1 v en rs l 0 CAT4101\nR1 rs 0 750\n"
            "Ve en 0 PULSE(0 3 1u 10n 10n 5u 9u)\n"
            "D1 a b LED1\nD2 b c LED1\nVm c l 0\n.tran 9u" + LED, "CAT4101")["i(vm)"]
    assert at(s, 5e-6) == OK(0.64, rel=0.02) and at(s, 8e-6) < 1e-4


def test_led_step_down(logic_sim):
    s = run("V1 v 0 24\nX1 v sw cs r dm 0 LM3404\nR1 v r 137k\nD9 0 sw SB360\nL1 sw a 47u\n"
            "D1 a b LED1\nD2 b c LED1\nVm c cs 0\nR2 cs 0 0.22\n.tran 0 100u 0 20n" + LED,
            "LM3404", "SB360")
    amps = s["i(vm)"].y[s["i(vm)"].t > 6e-5]
    assert amps.min() == OK(0.2 / 0.22, rel=0.03) and amps.max() < 1.3
    start = rises(s["v(sw)"], 12, 6e-5)
    assert falls(s["v(sw)"], 12, start) - start == OK(1.35e-10 * 137e3 / 24, rel=0.1)


@pytest.mark.parametrize("celsius", [0, 25, 100])
def test_current_source(logic_sim, celsius):
    for volts in (1.5, 30):
        s = run(f"V1 p 0 {volts}\nX1 p r a LM334\nR1 r a 677\nVm a 0 0\n.temp {celsius}\n"
                ".tran 100u", "LM334")
        assert at(s["i(vm)"], 1e-4) == OK(1e-4 * (1 + (celsius - 25) / 298), rel=0.02)


# --- motor drivers

DRIVERS = {"DRV8870": (24, "X1 v a b r s 0 o1 o2 DRV8870\nVr r 0 3.3\nRs s 0 .2"),
           "DRV8833": (6, "X1 v a b l s 0 o1 o2 DRV8833\nVl l 0 3.3\nRs s 0 .2"),
           "DRV8837": (5, "X1 v l a b l 0 o1 o2 DRV8837\nVl l 0 3.3")}


@pytest.mark.parametrize("name", DRIVERS)
def test_motor_driver(logic_sim, name):
    volts, net = DRIVERS[name]
    s = run(f"V1 v 0 {volts}\n{net}\nVa a 0 PWL(0 0 20u 0 20.1u 3 .5m 3 .5001m 0)\n"
            f"Vb b 0 PWL(0 0 1m 0 1.0001m 3)\nR1 o1 x {2 * volts}\nL1 x y .5m\nVm y o2 0\n"
            ".tran 0 1.5m 0 500n", name)["i(vm)"]
    assert [at(s, t) for t in (.48e-3, .95e-3, 1.45e-3)] == OK([.485, 0, -.485], abs=0.015)


@pytest.mark.parametrize("name, ohms, amps", [
    ("DRV8870", 3, 1.65), ("DRV8833", 2, 1), ("DRV8871", 3, 1.5)])
def test_current_limit_from_the_start(logic_sim, name, ohms, amps):
    """The limit also works if the input is on before the simulation starts."""
    volts, net = DRIVERS.get(name, (24, "X1 v a b l 0 o1 o2 DRV8871\nRl l 0 42.7k"))
    s = run(f"V1 v 0 {volts}\n{net}\nVa a 0 3.3\nVb b 0 0\nR1 o1 x {ohms}\nL1 x y 1m\nVm y o2 0\n"
            ".tran 0 1.5m 0 200n", name)["i(vm)"]
    late = s.y[s.t > 1e-3]
    assert late.max() == OK(amps, rel=0.05) and late.min() > 0.8 * amps


@pytest.mark.parametrize("name, delay", [("UCC27201", 20e-9), ("UCC27714", 90e-9)])
def test_half_bridge_driver(logic_sim, name, delay):
    s = run("V1 v 0 12\nVs vs 0 100\nVh h 0 PULSE(0 5 1u 2n 2n .5u 9u)\n"
            "Vl l 0 PULSE(0 5 2u 2n 2n .5u 9u)\n"
            f"Vb b vs 11.5\nX1 h l v 0 b ho vs lo {name}\nC1 ho vs 1n\nC2 lo 0 1n\n.tran 3u", name)
    assert rises(s["v(ho)"], 101.2) - 1.001e-6 == OK(delay, rel=0.25)
    assert rises(s["v(lo)"], 1.2) - 2.001e-6 == OK(delay, rel=0.25)
    assert at(s["v(ho)"], 1.4e-6) == OK(111.5, abs=0.1)
    assert at(s["v(lo)"], 1.4e-6) == OK(0, abs=0.05)


def test_isolated_driver(logic_sim):
    s = run("V1 v 0 5\nVa a 0 PULSE(0 3.3 1u 2n 2n .5u 2u)\nVd d 0 PULSE(0 3.3 2.9u 2n 2n 1 2)\n"
            "V2 p s 12\nV3 s 0 300\nV4 q 0 7\nX1 a a d v 0 p oa s q ob 0 UCC21520\nC1 oa s 1n\n"
            ".tran 4u", "UCC21520")
    assert rises(s["v(oa)"], 301.2) - 1.001e-6 == OK(35e-9, abs=10e-9)
    assert at(s["v(oa)"], 1.4e-6) == OK(312, abs=0.1) and at(s["v(oa)"], 3.4e-6) == OK(300, abs=0.1)
    assert abs(s["v(ob)"].y).max() < 0.1                            # 7 V is too little


# --- amplifiers, comparators and signal chips

@pytest.mark.parametrize("name, volts, gain, rate", [
    ("OPA2134", 15, 1, 20e6), ("OPA1656", 15, 1, 24e6), ("OPA810", 5, 2, 200e6),
    ("OPA855", 2.5, 7, 2750e6)])
def test_fast_op_amp(logic_sim, name, volts, gain, rate):
    time = 40 * volts / rate
    top = 453 if gain > 1 else 1
    s = run(f"V1 p 0 {volts}\nV2 n 0 -{volts}\n"
            f"Vi i 0 PULSE({-volts / gain} {volts / gain} {time} 1p 1p 1 2)\n"
            f"X1 i m p n o {name}\nR1 o m {top}\nR2 m 0 {453 / (gain - 1) if gain > 1 else 1e9}\n"
            f"R3 o 0 1k\n.tran {2 * time}", name)["v(o)"]
    assert 0.6 * volts / (rises(s, .3 * volts) - rises(s, -.3 * volts)) == OK(rate, rel=0.25)
    assert at(s, 2 * time) > 0.55 * volts


@pytest.mark.parametrize("name, slowest", [("LMV393", 400e-9), ("TLV3601", 5e-9)])
def test_comparator(logic_sim, name, slowest):
    s = run("V1 v 0 5\nVi i 0 PULSE(2.4 2.6 100n 1n 1n 1u 4u)\nVr r 0 2.5\n"
            f"X1 i r v 0 o {name}\nR1 v o 5.1k\nC1 o 0 5p\n.tran 2u", name)["v(o)"]
    assert 0 < rises(s, 2.5, 1e-7) - 100.5e-9 < slowest
    assert 0 < falls(s, 2.5, 1.05e-6) - 1101.5e-9 < slowest


@pytest.mark.parametrize("name, volts, least", [
    ("SN75176B", 5, 1.5), ("THVD1450", 5, 2.1), ("THVD1450", 3.3, 1.5)])
def test_rs485(logic_sim, name, volts, least):
    s = run(f"V1 v 0 {volts}\nVd d 0 PULSE(0 3 200n 1n 1n 500n 1u)\nX1 r1 v v d a b v 0 {name}\n"
            f"X2 r 0 0 0 a b v 0 {name}\nR1 a b 54\n.tran 1u", name)
    for time, sign in ((180e-9, -1), (600e-9, 1)):
        assert (at(s["v(a)"], time) - at(s["v(b)"], time)) * sign > least
        assert at(s["v(r)"], time) == OK(volts if sign > 0 else 0, abs=0.4)


def test_rs232_and_can(logic_sim):
    s = run("V1 v 0 3.3\nVi i 0 PULSE(0 3.3 10u 10n 10n 20u 40u)\n"
            "X1 v 0 p n i o 0 o2 o r o2 r2 MAX3232\nR1 o 0 3k\n.tran 0 40u 0 100n", "MAX3232")
    assert at(s["v(o)"], 8e-6) > 5 and at(s["v(o)"], 28e-6) < -5
    assert at(s["v(r)"], 28e-6) == OK(3.3, abs=0.1) and at(s["v(r)"], 8e-6) == OK(0, abs=0.1)
    s = run("V1 v1 0 3.3\nV2 v2 g2 5\nVg g2 0 200\nVt t 0 PULSE(3.3 0 1u 2n 2n 1u 2u)\n"
            "X1 v1 r t 0 g2 cl ch v2 ISO1050\nR1 ch cl 60\n.tran 3u", "ISO1050")
    bus = [at(s["v(ch)"], t) - at(s["v(cl)"], t) for t in (.9e-6, 1.9e-6)]
    assert bus[0] == OK(0, abs=0.05) and 1.5 < bus[1] < 3
    assert at(s["v(r)"], .9e-6) == OK(3.3, abs=0.1) and at(s["v(r)"], 1.9e-6) == OK(0, abs=0.1)


@pytest.mark.parametrize("volts, end", [(0, 6e-4), (2.5, 2e-4), (5, 2e-4)])
def test_pll_oscillator(logic_sim, volts, end):
    s = run(f"V1 i 0 {volts}\nX1 0 0 p1 p2 i 0 o CD4046 R1=10k R2=100k C1=1n\n.tran {end}",
            "CD4046")["v(o)"]
    start = rises(s, 2.5, end / 3)
    want = 1 / (100e3 * 1.032e-9) + volts / 5 / (10e3 * 1.032e-9)
    assert 1 / (rises(s, 2.5, start + 1e-7) - start) == OK(want, rel=0.02)


def test_pll_locks(logic_sim):
    s = run("V1 i 0 PULSE(0 5 0 50n 50n 10u 20u)\nX1 i o p1 p2 f 0 o CD4046\nR1 p2 f 20k\nR2 f g 2k\n"
            "C1 g 0 20n\n.tran 0 3m 0 1u uic", "CD4046")["v(o)"]
    edges = [t for t in crossings(s, 2.5) if t > 2.5e-3]
    assert np.diff(edges).mean() == OK(20e-6, rel=0.005)


@pytest.mark.parametrize("tone, heard", [(1, True), (1.04, True), (1.2, False)])
def test_tone_decoder(logic_sim, tone, heard):
    s = run(f"V1 v 0 5\nVi a 0 SIN(0 .2 {909.1 * tone})\nC1 a i 1u\nX1 i lf of o v 0 LM567\n"
            "C2 lf 0 1u\nC3 of 0 2.2u\nR1 v o 5k\n.tran 0 100m 0 20u", "LM567")["v(o)"]
    assert at(s, 99e-3) == OK(0 if heard else 5, abs=0.3)


@pytest.mark.parametrize("name, supply, volts", [
    ("LM2907", "V1 v 0 12", 12), ("LM2917", "V1 w 0 12\nR9 w v 470", 7.56)])
def test_frequency_to_voltage(logic_sim, name, supply, volts):
    s = run(f"{supply}\nVi t 0 SIN(0 1 1k)\nX1 t c1 c2 e v v e 0 {name}\nC1 c1 0 10n\nR1 c2 0 50k\n"
            "C2 c2 0 100n\nR2 e 0 10k\n.tran 0 50m 0 10u", name)
    assert mean(s["v(c2)"], 40e-3, 50e-3) == OK(volts * 1e3 * 10e-9 * 50e3, rel=0.03)
    assert mean(s["v(e)"], 40e-3, 50e-3) == OK(mean(s["v(c2)"], 40e-3, 50e-3), abs=0.1)


def test_multiplier(logic_sim):
    s = run("V1 p 0 15\nV2 n 0 -15\nVx x 0 SIN(0 10 10k)\nVy y 0 PWL(0 -10 200u 10)\n"
            "X1 x 0 y 0 o 0 o p n MPY634\nR1 o 0 2k\n.tran 0 200u 0 100n", "MPY634")
    for t in np.linspace(1e-6, 199e-6, 60):
        assert at(s["v(o)"], t) == OK(at(s["v(x)"], t) * at(s["v(y)"], t) / 10, abs=0.03)


def test_universal_filter(logic_sim):
    """Three outputs at once: at 1 kHz with Q = 3.5, low-pass 1 and band-pass 0 for DC."""
    s = run("V1 p 0 15\nV2 n 0 -15\nVs i 0 PULSE(0 1 0 1u 1u 1 2)\n"
            "X1 lp hp bp i1 i2 i3 f1 f2 0 ao ao p n 0 UAF42\nR1 i i3 50k\nR2 i3 0 10k\n"
            "R3 hp f1 159.15k\nR4 bp f2 159.15k\n.tran 0 10m 0 5u", "UAF42")
    end = 2 * (1 / 7)
    assert at(s["v(lp)"], 10e-3) == OK(end, rel=0.01)
    assert at(s["v(bp)"], 10e-3) == OK(0, abs=0.01) and at(s["v(hp)"], 10e-3) == OK(0, abs=0.01)
    damping = 1 / 7
    peak = 1 + np.exp(-np.pi * damping / np.sqrt(1 - damping ** 2))
    assert s["v(lp)"].y.max() == OK(end * peak, rel=0.02)


def test_current_loop(logic_sim):
    s = run("V1 p 0 24\nX1 ii ir vr io b e p XTR117\nQ1 p b e BD139\nVs s ir PWL(0 .4 1m .4 9m 2)\n"
            "R1 s ii 10k\nR2 vr ir 10k\nR3 io 0 250\nR4 ir 0 1G\n.tran 0 10m", "XTR117", "BD139")
    assert at(s["v(io)"], .9e-3) / 250 == OK(4e-3, rel=0.01)
    assert at(s["v(io)"], 9.9e-3) / 250 == OK(20e-3, rel=0.01)
    assert at(s["v(vr)"], 5e-3) - at(s["v(ir)"], 5e-3) == OK(5, abs=0.05)


def test_double_timer(logic_sim):
    s = run("V1 v 0 5\nR1 v d 1k\nR2 d t 1k\nC1 t 0 10n\nX1 0 t o v c t d v NE556\n.tran 80u",
            "NE556")["v(o)"]
    edges = [t for t in crossings(s, 2) if t > 20e-6]
    assert np.diff(edges).mean() == OK(.693 * 3e3 * 10e-9, rel=0.08)


def test_every_new_part_has_a_model():
    parts = library()
    for name in ("LM567", "TPS63020", "74LVC1G17", "SCT30N120", "XTR117"):
        assert name.lower() in parts.models and any(p.value == name for p in parts.parts.values())
