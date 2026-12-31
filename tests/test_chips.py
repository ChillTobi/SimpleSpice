"""The chips of chips.lib against the typical values of their datasheets."""

import numpy as np
import pytest
from test_library import run

from simplespice.library import library

PARTS = {p.id: p for p in library().parts.values()}
OPAMPS = ["OPA376", "OPA228", "OPA1641", "OPA188", "OPA197", "OPA172", "TL061", "LMV321", "TLC271",
          "THS4031", "OPA690", "LM6171"]


def at(signal, time):
    return float(np.interp(time, signal.t, signal.y))


def crossings(signal, level):
    """Times when the signal goes up through a level."""
    y = signal.y - level
    k = np.flatnonzero((y[:-1] < 0) & (y[1:] >= 0))
    return signal.t[k] - y[k] * (signal.t[k + 1] - signal.t[k]) / (y[k + 1] - y[k])


def mean(signal, start):
    keep = signal.t >= start
    t, y = signal.t[keep], signal.y[keep]
    return float(np.sum((y[1:] + y[:-1]) / 2 * np.diff(t)) / (t[-1] - t[0]))


@pytest.mark.parametrize("name", OPAMPS)
def test_opamps(logic_sim, name, load="10k"):
    """A follower: exact, and as fast as the slew rate. A gain of 100 shows the bandwidth."""
    part = PARTS[name]
    half = min(part.specs["Vmax"], 30) / 2
    rate = part.specs["SR"]
    step = min(half / 2, 5)
    time = max(step / rate, 1 / part.specs["GBW"]) * 40
    s = run(f"V1 vcc 0 {half}\nV2 vee 0 {-half}\nVi i 0 PWL(0 0 {time / 10} 0 {time / 10 * 1.001} "
            f"{step})\n"
            f"X1 i o vcc vee o {name}\nRl o 0 {load}\n.tran 0 {time} 0 {time / 2000}", name)
    out = s["v(o)"]
    assert at(out, time) == pytest.approx(step, rel=0.002)
    t1, t2 = crossings(out, 0.3 * step)[0], crossings(out, 0.5 * step)[0]
    limit = 0.2 * step / (t2 - t1)
    assert limit <= rate * 1.05
    # small steps are limited by the bandwidth instead
    if step * 6.28 * part.specs["GBW"] > 6 * rate:
        assert limit == pytest.approx(rate, rel=0.07)
    gain = 100
    f = part.specs["GBW"] / gain
    s = run(f"V1 vcc 0 {half}\nV2 vee 0 {-half}\nVi i 0 SIN(0 {half / 3000} {f})\n"
            f"X1 i m vcc vee o {name}\n"
            f"R1 o m {100 * (gain - 1)}\nR2 m 0 100\n.tran 0 {12 / f} {8 / f} {1 / f / 200}", name)
    found = float(np.ptp(s["v(o)"].y)) / 2 / (half / 3000)
    assert found == pytest.approx(gain / np.sqrt(2), rel=0.12)


@pytest.mark.parametrize("name, delay", [("TLV3201", 43e-9), ("LMV7239", 75e-9), ("TLV7011", 285e-9),
                                         ("TLC372", 200e-9)])
def test_comparators(logic_sim, name, delay):
    drive = 0.1 if name != "TLC372" else 0.01
    s = run(f"V1 vcc 0 5\nVr r 0 2.5\nVi i 0 PULSE({2.5 - 0.1} {2.5 + drive} 1u 1n 1n 5u 20u)\n"
            f"X1 i r vcc 0 o {name}\nRp vcc o {'5.1k' if name == 'TLC372' else '1Meg'}\nCl o 0 15p\n"
            ".tran 0 10u 0 5n", name)
    out = s["v(o)"]
    assert at(out, 0.9e-6) < 0.2 and at(out, 5.5e-6) > 4.8 and at(out, 9.9e-6) < 0.2
    assert crossings(out, 2.5)[0] - 1e-6 == pytest.approx(delay, rel=0.35)


@pytest.mark.parametrize("name, k", [("INA821", 49.4), ("INA826", 49.4), ("INA333", 100)])
def test_instrumentation_amplifiers(logic_sim, name, k):
    s = run(f"V1 vcc 0 5\nVc c 0 2.5\nVd p c 10m\nVr ref 0 1\nX1 p c a b vcc 0 o ref {name}\nRg a b 1k\n"
            "Rl o 0 10k\n.tran 0 10m", name)
    assert at(s["v(o)"], 10e-3) == pytest.approx(1 + 0.01 * (1 + k), rel=0.005)


@pytest.mark.parametrize("name", ["INA105", "INA134"])
def test_difference_amplifiers(logic_sim, name):
    s = run(f"V1 vcc 0 15\nV2 vee 0 -15\nVa a 0 7\nVb b 0 4\nVr ref 0 0.5\n"
            f"X1 a b vcc vee o ref o {name}\n"
            "Rl o 0 10k\n.tran 0 1m", name)
    assert at(s["v(o)"], 1e-3) == pytest.approx(3.5, rel=0.001)


FIXED = ["LP2985_3V3", "LP2985_5V", "UA78M05", "UA78M12", "LM1085_3V3", "LM1085_5V", "LM1085_12V",
         "LP38693_3V3", "LP38693_5V", "TLV70218", "TLV70233", "TPS73633", "TLV761_3V3", "TLV761_5V"]


@pytest.mark.parametrize("name", FIXED)
def test_voltage_regulators(logic_sim, name):
    specs = PARTS[name].specs
    volts, amps, drop = specs["Vout"], specs["Iout"], specs["Vdrop"]
    top = min(volts + drop + 2, specs["Vinmax"])
    s = run(f"V1 in 0 PWL(0 0 1m {top} 3m {top} 13m {volts + drop - 0.3})\nX1 in 0 out {name}\n"
            f"Rl out 0 {volts / amps}\nC1 out 0 10u\n.tran 0 13m 0 20u", name)
    vin, out = s["v(in)"], s["v(out)"]
    assert at(out, 3e-3) == pytest.approx(volts, rel=0.012)
    k = int(np.flatnonzero((out.t > 3e-3) & (out.y < 0.98 * at(out, 3e-3)))[0])
    assert vin.y[k] - out.y[k] == pytest.approx(drop, abs=0.03 + 0.12 * drop)


@pytest.mark.parametrize("name, amps", [("LM317L", 0.1), ("LM1085_ADJ", 3)])
def test_adjustable_regulators(logic_sim, name, amps):
    s = run(f"V1 in 0 PWL(0 0 1m 9)\nX1 in adj out {name}\nR1 out adj 240\nR2 adj 0 720\n"
            f"Rl out 0 {5 / amps}\nC1 out 0 10u\n.tran 0 20m", name)
    assert at(s["v(out)"], 20e-3) == pytest.approx(5.03, rel=0.015)


BUCKS = ["TPS54331", "TPS54231", "TPS54360", "TPS54240", "LM22676_ADJ", "LM2674_ADJ", "LM2678_ADJ",
         "TPS5450"]


@pytest.mark.parametrize("name", BUCKS)
def test_step_down_converters(logic_sim, name):
    specs = PARTS[name].specs
    amps, ref, f = specs["Iout"] * 0.6, specs["Vout"], specs["Fsw"]
    coil = 5 * 0.6 / (0.3 * specs["Iout"] * f)
    s = run(f"V1 in 0 PWL(0 0 50u 12)\nX1 in sw 0 fb en {name}\nD1 0 sw DS\nL1 sw out {coil}\n"
            f"C1 out e {100e-6 * specs['Iout'] / 3 * 260e3 / f * 3}\nRe e 0 30m\n"
            f"R1 out fb {(5 / ref - 1) * 10}k\nR2 fb 0 10k\nRl out 0 {5 / amps}\n"
            f".model DS D(Is=1u Rs=20m Cjo=100p)\n.tran 0 {500 / f} 0 {0.05 / f}", name)
    late = 440 / f
    assert mean(s["v(out)"], late) == pytest.approx(5, rel=0.02)
    pulses = crossings(s["v(sw)"], 6)
    pulses = pulses[pulses > late]
    assert len(pulses) == pytest.approx(60, abs=2)


@pytest.mark.parametrize("name, vin, volts, load, coil, rc, cc, stop", [
    ("LM2577_ADJ", 5, 12, 24, "100u", "2.2k", "330n", 25e-3),
    ("TPS55340", 5, 12, 12, "10u", "2.4k", "100n", 3e-3),
    ("TPS61170", 5, 12, 60, "10u", "10k", "4.7n", 0.8e-3)])
def test_step_up_converters(logic_sim, name, vin, volts, load, coil, rc, cc, stop):
    s = run(f"V1 in 0 PWL(0 0 10u {vin})\nX1 in sw 0 fb c {name}\nL1 in sw {coil}\nD1 sw out DS\n"
            f"C1 out e {'470u' if name == 'LM2577_ADJ' else '22u'}\nRe e 0 20m\n"
            f"R1 out fb {(volts / 1.229 - 1) * 10}k\nR2 fb 0 10k\nRl out 0 {load}\nRc c c1 {rc}\n"
            f"Cc c1 0 {cc}\n.model DS D(Is=1u Rs=20m Cjo=50p)\n.tran 0 {stop}", name)
    assert mean(s["v(out)"], stop * 0.9) == pytest.approx(volts, rel=0.02)


@pytest.mark.parametrize("name, vcc", [("LMC555", 5), ("TLC555", 5), ("LMC555", 1.5), ("LMC555", 12)])
def test_cmos_timers(logic_sim, name, vcc):
    s = run(f"V1 vcc 0 {vcc}\nX1 0 c o vcc cv c d vcc {name}\nR1 vcc d 100k\nR2 d c 100k\nC1 c 0 1n\n"
            "Rl o 0 100k\n.tran 0 1.5m", name)
    period = np.diff(crossings(s["v(o)"], vcc / 2)[1:])
    assert period.mean() == pytest.approx(0.693 * 300e3 * 1e-9, rel=0.03)
    assert s["v(o)"].y.max() > 0.95 * vcc and s["v(o)"].y.min() < 0.05


def test_gate_drivers(logic_sim):
    s = run("V1 vdd 0 12\nVi i 0 PULSE(0 3.3 100n 5n 5n 500n)\nX1 i vdd 0 o UCC27324\nCl o 0 1.8n\n"
            ".tran 0 1u 0 1n", "UCC27324")
    out = s["v(o)"]
    assert crossings(out, 6)[0] - 102.5e-9 == pytest.approx(25e-9, abs=8e-9)
    assert out.y.max() > 11.9 and at(out, 0.95e-6) < 0.1
    s = run("V1 vcc 0 12\nVh h 0 PULSE(0 3.3 5u 5n 5n 4u 10u)\nVl l 0 PULSE(0 3.3 0.2u 5n 5n 4u 10u)\n"
            "X1 h l vcc 0 vb ho vs lo UCC27211\nCb vb vs 100n\nM1 bus ho vs vs NM\nM2 vs lo 0 0 NM\n"
            "Vb bus 0 48\nRl vs 0 100\n.model NM VDMOS(Rg=1 Vto=3 Rd=10m Kp=50 Cgs=1n Cjo=300p "
            "Cgdmax=300p "
            "Cgdmin=30p Is=1p)\n.tran 0 20u 0 10n", "UCC27211")
    assert at(s["v(vs)"], 18e-6) == pytest.approx(48, abs=0.3)
    assert at(s["v(ho)"], 18e-6) - at(s["v(vs)"], 18e-6) == pytest.approx(11.2, abs=0.6)


def test_sample_and_hold(logic_sim):
    s = run("V1 vcc 0 15\nV2 vee 0 -15\nVi i 0 SIN(0 5 1k)\nVg g 0 PULSE(0 5 100u 0.1u 0.1u 30u 200u)\n"
            "X1 i o h g 0 vcc vee LF398\nCh h 0 10n\nRl o 0 10k\n.tran 0 1m 0 1u", "LF398")
    for n in range(4):
        now = (130 + 200 * n) * 1e-6
        value = 5 * np.sin(2 * np.pi * 1e3 * now)
        assert at(s["v(o)"], now + 5e-6) == pytest.approx(value, abs=0.05)
        assert at(s["v(o)"], now + 160e-6) == pytest.approx(value, abs=0.05)


def test_voltage_to_frequency_converter(logic_sim):
    """f = V/2.09 * RS/RL /(Rt*Ct), 1 kHz for each volt with the datasheet's values."""
    s = run("V1 vcc 0 15\nVi i 0 5\nX1 o rs f 0 rt o vi vcc LM331\nRi i vi 100k\nCi vi 0 100n\n"
            "Rs rs 0 14.2k\n"
            "Rl o 0 100k\nCl o 0 1u\nRt vcc rt 6.8k\nCt rt 0 10n\nRp vcc f 10k\n.ic v(o)=5\n"
            ".tran 0 20m 0 2u",
            "LM331")
    pulses = crossings(s["v(f)"], 7.5)
    pulses = pulses[pulses > 5e-3]
    f = (len(pulses) - 1) / (pulses[-1] - pulses[0])
    assert f == pytest.approx(5 / 2.09 * 14.2 / 100 / (6.8e3 * 10e-9), rel=0.04)


def test_transconductance_amplifier(logic_sim):
    s = run("V1 vcc 0 15\nV2 vee 0 -15\nVi i 0 PWL(0 0 1m 10m 2m 300m 3m 300m)\nIb 0 b 500u\n"
            "X1 i 0 b o bo vcc vee o LM13700\nRo o 0 5k\nRb bo vee 10k\n.tran 0 3m 0 10u", "LM13700")
    # 9600 uS and 500 uA
    assert at(s["v(o)"], 1e-3) / 5000 == pytest.approx(0.0096 * 0.01, rel=0.05)
    assert at(s["v(o)"], 3e-3) / 5000 == pytest.approx(500e-6, rel=0.05)
    assert at(s["v(o)"], 3e-3) - at(s["v(bo)"], 3e-3) == pytest.approx(1.3, abs=0.25)


@pytest.mark.parametrize("bar", [True, False])
def test_bar_graph(logic_sim, bar):
    leds = "\n".join(f"D{i} vl l{i} DL" for i in range(1, 11))
    s = run(f"V1 vp 0 5\nVl vl 0 5\nVs s 0 PWL(0 0 11m 1.408)\n{leds}\n.model DL D(Is=1e-18 N=2)\n"
            f"X1 {' '.join(f'l{i}' for i in range(1, 11))} s 0 r r 0 {'vp' if bar else 'm'} vp 0 "
            "LM3914\n"
            "Rr r 0 1.28k\n.tran 0 11m 0 20u", "LM3914")
    for step in range(11):
        time = (step + 0.5) * 1e-3
        on = [at(s[f"v(l{i})"], time) < 3.4 for i in range(1, 11)]
        assert sum(on) == (step if bar else min(step, 1)), step
        assert step == 0 or on[step - 1]


def test_rs232(logic_sim):
    s = run("V1 vcc 0 5\nVi i 0 PULSE(0 5 20u 0.1u 0.1u 50u)\n"
            "X1 vcc 0 p n i t vcc t2 t r r2 ro2 MAX232\n"
            "Rl t 0 3k\nRr r2 0 10k\n.tran 0 120u 0 0.2u", "MAX232")
    assert at(s["v(p)"], 5e-6) == pytest.approx(8.5, abs=0.7) and at(s["v(n)"], 60e-6) < -7
    assert at(s["v(t)"], 15e-6) > 6 and at(s["v(t)"], 60e-6) < -6
    assert at(s["v(r)"], 15e-6) < 0.4 and at(s["v(r)"], 60e-6) > 4.8


@pytest.mark.parametrize("name, ohms", [("LMC7660", 55), ("LM2662", 3.5), ("TPS60400", 15)])
def test_charge_pumps(logic_sim, name, ohms):
    s = run(f"V1 in 0 5\nX1 in 0 o {name}\nRl o 0 1k\n.tran 0 1m", name)
    assert at(s["v(o)"], 1e-3) == pytest.approx(-5 * 1000 / (1000 + ohms), rel=0.002)
    assert -at(s["i(v1)"], 1e-3) == pytest.approx(5e-3, rel=0.4)


def test_rs485(logic_sim):
    s = run("V1 vcc 0 3.3\nVd d 0 PULSE(0 3.3 5u 10n 10n 10u 20u)\nVe e 0 PWL(0 3.3 30u 3.3 30.1u 0)\n"
            "Rt1 a b 120\nRt2 a b 120\nX1 r1 vcc e d a b vcc 0 SN65HVD72\n"
            "X2 r2 0 0 vcc a b vcc 0 SN65HVD72\n.tran 0 50u 0 50n", "SN65HVD72")
    assert at(s["v(a)"], 12e-6) - at(s["v(b)"], 12e-6) == pytest.approx(2, abs=0.35)
    assert at(s["v(a)"], 20e-6) - at(s["v(b)"], 20e-6) == pytest.approx(-2, abs=0.35)
    assert at(s["v(r2)"], 12e-6) > 3 and at(s["v(r2)"], 20e-6) < 0.3
    assert at(s["v(r2)"], 48e-6) > 3        # nobody drives the bus


def test_can_bus(logic_sim):
    s = run("V1 vcc 0 3.3\nVd d 0 PULSE(3.3 0 2u 10n 10n 2u)\nVe e 0 PULSE(3.3 0 6u 10n 10n 2u)\n"
            "Rt1 h l 120\nRt2 h l 120\nX1 d r1 0 h l v1 vcc 0 SN65HVD230\n"
            "X2 e r2 0 h l v2 vcc 0 SN65HVD230\n"
            ".tran 0 10u 0 10n", "SN65HVD230")
    for time, dominant in ((1.5e-6, 0), (3.8e-6, 1), (5.5e-6, 0), (7.8e-6, 1), (9.8e-6, 0)):
        difference = at(s["v(h)"], time) - at(s["v(l)"], time)
        assert difference == pytest.approx(2 if dominant else 0, abs=0.35), time
        for pin in ("v(r1)", "v(r2)"):
            assert (at(s[pin], time) < 0.4) == bool(dominant)
