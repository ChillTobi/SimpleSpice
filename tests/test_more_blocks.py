"""The parts of more_blocks.lib: control, generators, test pulses, radio and cables."""

import re
import sys
from pathlib import Path

import numpy as np
import pytest
from test_chips import at, crossings, mean
from test_library import run
from test_rf import level, tone

from simplespice.library import library

FILE = Path(sys.modules["simplespice.library"].__file__).parent / "more_blocks.lib"
HELPERS = {"SPWM1", "ESDPULSE", "AUTOPULSE", "IQLOW"}


def test_every_part_is_in_the_catalogue():
    names = set(re.findall(r"^\.subckt (\S+)", FILE.read_text(encoding="utf-8"), re.M)) - HELPERS
    assert names <= {p.value for p in library().parts.values()} and len(names) == 84


def response(net, model, *frequencies, out="o"):
    """Amplitude and phase in degrees for 1 V at i."""
    found = []
    for f in frequencies:
        y = complex(np.asarray(run(f"V1 i 0 0 AC 1\nX1 i {out} {net}\n.ac lin 1 {f} {f}",
                                   model)[f"v({out})"].y)[0])
        found.append((abs(y), np.degrees(np.angle(y))))
    return found


@pytest.mark.parametrize("net, exact", [
    ("DERIV K=1m Tf=10u", lambda s: 1e-3 * s / (1 + 1e-5 * s)),
    ("LAG K=3 Tau=1m", lambda s: 3 / (1 + 1e-3 * s)),
    ("LAG2 K=2 F=1k D=0.2", lambda s: 2 / (1 + 0.4 * s / 6283.185 + (s / 6283.185) ** 2)),
    ("LEADLAG K=2 Fz=100 Fp=10k", lambda s: 2 * (1 + s / 628.3185) / (1 + s / 62831.85)),
    ("ALLPASS F=1k", lambda s: (1 - s / 6283.185) / (1 + s / 6283.185)),
    ("NOTCH F=1k Q=2", lambda s: (1 + (s / 6283.185) ** 2)
     / (1 + s / 6283.185 / 2 + (s / 6283.185) ** 2))], ids=lambda x: str(x).split()[0])
def test_transfer_functions(net, exact):
    places = (100, 700, 1000, 20e3)
    for f, (size, phase) in zip(places, response(net, net.split()[0], *places)):
        wanted = exact(2j * np.pi * f)
        assert size == pytest.approx(abs(wanted), rel=1e-3, abs=1e-3), f
        if size > 0.01:
            assert abs((phase - np.degrees(np.angle(wanted)) + 180) % 360 - 180) < 0.2, f


def test_lag_over_time(logic_sim):
    s = run("Vi i 0 PULSE(0 1 1m 1n 1n 1 2)\nX1 i a LAG Tau=1m\nX2 i b LAG2 F=1k D=0.2\n"
            "X3 i c DERIV K=1m Tf=0.1m\n"
            ".tran 0 9m 0 5u", "LAG", "LAG2", "DERIV")
    assert at(s["v(a)"], 2e-3) == pytest.approx(1 - np.exp(-1), abs=0.005)
    assert s["v(b)"].y.max() == pytest.approx(1 + np.exp(-np.pi * 0.2 / 0.96**0.5), abs=0.01)
    assert s["v(c)"].y.max() == pytest.approx(10, rel=0.06) and abs(at(s["v(c)"], 5e-3)) < 0.01


def test_functions(logic_sim):
    s = run("Va a 0 PWL(0 -2 1m 2)\nVb b 0 0.5\nX1 a o1 DEADBAND W=0.5\nX2 a b o2 MINIMUM\n"
            "X3 a b o3 MAXIMUM\nX4 a o4 SQROOT K=2\nX5 a o5 POWFN K=3 N=3\nX6 a o6 LOGFN K=2 Ref=0.1\n"
            "X7 a o7 EXPFN K=2 V0=0.5\n.tran 0 1m 0 2u", "DEADBAND", "MINIMUM", "MAXIMUM", "SQROOT",
            "POWFN", "LOGFN", "EXPFN")
    for time in (0.1e-3, 0.4e-3, 0.55e-3, 0.9e-3):
        a = at(s["v(a)"], time)
        wanted = {1: np.sign(a) * max(abs(a) - 0.5, 0), 2: min(a, 0.5), 3: max(a, 0.5),
                  4: 2 * max(a, 0) ** 0.5, 5: 3 * a**3, 7: 2 * np.exp(2 * a)}
        if a > 0:
            wanted[6] = 2 * np.log10(a / 0.1)
        for k, value in wanted.items():
            assert at(s[f"v(o{k})"], time) == pytest.approx(value, rel=0.01, abs=0.01), (k, a)


def test_slew_rate(logic_sim):
    s = run("Vi i 0 PULSE(0 1 1m 1n 1n 4m 20m)\nX1 i o SLEWRATE Up=1k Down=500\n.tran 0 9m 0 5u",
            "SLEWRATE")["v(o)"]
    assert at(s, 1.5e-3) == pytest.approx(0.5, abs=0.01) and at(s, 4e-3) == pytest.approx(1, abs=0.005)
    assert at(s, 6e-3) == pytest.approx(0.5, abs=0.01) and at(s, 8e-3) == pytest.approx(0, abs=0.005)


def test_peak_detector(logic_sim):
    s = run("Vi i 0 SIN(0 2 10k 0 200)\nVr r 0 PULSE(0 5 2m 1u 1u 10u 1)\nX1 i r o PEAKDET Tau=10m\n"
            ".tran 0 3m 0 1u", "PEAKDET")["v(o)"]
    first = 2 * np.exp(-200 * 25e-6)
    assert at(s, 0.1e-3) == pytest.approx(first, abs=0.03)
    assert at(s, 2.005e-3) < 0.1
    assert at(s, 2.9e-3) == pytest.approx(2 * np.exp(-200 * 2.025e-3 - 100 * 0.875e-3), rel=0.03)


def test_hysteresis_and_choice(logic_sim):
    s = run("Vi i 0 PWL(0 0 1m 5 2m 0)\nX1 i o HYSTERESIS On=3 Off=1 Lo=-1 Hi=2\nVa a 0 1\nVb b 0 4\n"
            "X2 a b i c CHOOSE\n.tran 0 2m 0 1u", "HYSTERESIS", "CHOOSE")
    times = crossings(s["v(o)"], 0.5)
    assert times[0] == pytest.approx(0.6e-3, abs=3e-6)
    assert [at(s["v(o)"], t) for t in (0.5e-3, 1.7e-3, 1.9e-3)] == pytest.approx([-1, 2, -1], abs=0.01)
    assert [at(s["v(c)"], t) for t in (0.3e-3, 0.8e-3)] == pytest.approx([1, 4], abs=0.01)


def test_vectors_of_three_phases(logic_sim):
    """Sines become constant values, and back again."""
    s = run("Va a 0 SIN(0 10 50 0 0 90)\nVb b 0 SIN(0 10 50 0 0 -30)\nVc c 0 SIN(0 10 50 0 0 210)\n"
            "X1 0 t ANGLE F0=50 Start=-0.5235987756\nX2 a b c t d q ABCDQ\nX3 d q t x y z DQABC\n"
            ".tran 0 40m 0 20u", "ANGLE", "ABCDQ", "DQABC")
    assert at(s["v(t)"], 30e-3) == pytest.approx(3 * np.pi - np.pi / 6, abs=0.002)
    for time in (5e-3, 17e-3, 33e-3):
        assert at(s["v(d)"], time) == pytest.approx(10 * np.cos(np.pi / 6), abs=0.02)
        assert at(s["v(q)"], time) == pytest.approx(10 * np.sin(np.pi / 6), abs=0.02)
        for one, other in ("ax", "by", "cz"):
            assert at(s[f"v({one})"], time) == pytest.approx(at(s[f"v({other})"], time), abs=0.02)


def test_three_phase_pwm(logic_sim):
    s = run("Va a 0 0.5\nVb b 0 -0.5\nX1 a b 0 h1 l1 h2 l2 h3 l3 SPWM3 F=10k Td=1u\n.tran 0 500u 0 50n",
            "SPWM3")
    high, low = s["v(h1)"], s["v(l1)"]
    t = np.linspace(1e-4, 5e-4, 40001)[:-1]
    h, n = np.interp(t, high.t, high.y) > 2.5, np.interp(t, low.t, low.y) > 2.5
    assert not np.any(h & n)
    # one microsecond of 100 is lost at each edge
    assert (h.mean(), n.mean()) == pytest.approx((0.74, 0.24), abs=0.003)
    assert np.mean(np.interp(t, s["v(h2)"].t, s["v(h2)"].y) > 2.5) == pytest.approx(0.24, abs=0.003)
    assert np.mean(np.interp(t, s["v(h3)"].t, s["v(h3)"].y) > 2.5) == pytest.approx(0.49, abs=0.003)


def test_timers(logic_sim):
    s = run("Vi i 0 PWL(0 0 1m 0 1.001m 5 1.3m 5 1.301m 0 1.6m 0 1.601m 5 4m 5 4.001m 0 4.3m 0 4.301m 5"
            " 4.5m 5 4.501m 0)\nX1 i a ONDELAY Td=0.5m\nX2 i b OFFDELAY Td=0.5m\nX3 i c ONESHOT T=0.5m\n"
            ".tran 0 6m 0 2u", "ONDELAY", "OFFDELAY", "ONESHOT")

    def edges(name):
        y = s[name]
        t = np.linspace(0, 6e-3, 60001)
        high = np.interp(t, y.t, y.y) > 2.5
        return [round(float(x) * 1e3, 2) for x in t[1:][high[1:] != high[:-1]]]
    assert edges("v(a)") == pytest.approx([2.1, 4], abs=0.015)
    assert edges("v(b)") == pytest.approx([1, 5], abs=0.015)
    assert edges("v(c)") == pytest.approx([1, 1.5, 1.6, 2.1, 4.3, 4.8], abs=0.015)


def test_phase_detector(logic_sim):
    """The current on average is the phase difference in turns."""
    s = run("V1 r 0 PULSE(0 5 1u 1n 1n 4.9u 10u)\nV2 f 0 PULSE(0 5 3u 1n 1n 4.9u 10u)\n"
            "X1 r f c u d PFD Icp=1m\nVc c x 0\nVx x 0 2.5\n.tran 0 101u 0 20n", "PFD")
    amps = s["i(vc)"]
    t = np.linspace(11e-6, 101e-6, 90001)[:-1]
    assert np.mean(np.interp(t, amps.t, amps.y)) == pytest.approx(0.2e-3, rel=0.02)
    assert mean(s["v(u)"], 11e-6) == pytest.approx(1, rel=0.03) and mean(s["v(d)"], 11e-6) < 0.05


def test_generators(logic_sim):
    s = run("X1 a 0 SAWTOOTH F=1k Lo=-1 Hi=3 Rise=0.5\nX2 b 0 BURST F=10k N=3 T=1m\n"
            "X3 c 0 CHIRP F1=1k F2=10k T=4m\n.tran 0 4m 0 1u", "SAWTOOTH", "BURST", "CHIRP")
    a = s["v(a)"]
    assert [at(a, t) for t in (1.25e-3, 1.5e-3, 1.75e-3)] == pytest.approx([1, 3, 1], abs=0.01)
    b = s["v(b)"]
    assert np.abs(b.y[b.t < 0.99e-3]).max() < 1e-6 and len(crossings(b, 0.5)) == 9
    ups = crossings(s["v(c)"], 0)
    middle = (ups[1:] + ups[:-1]) / 2
    assert 1 / np.diff(ups) == pytest.approx(1000 * 10 ** (middle / 4e-3), rel=0.02)


def test_noise(logic_sim):
    s = run("X1 a 0 NOISEGEN Vrms=10m Ts=1u\nR1 a 0 1Meg\n.tran 0 5m 0 0.5u", "NOISEGEN")["v(a)"]
    t = np.linspace(0, 5e-3, 20001)
    y = np.interp(t, s.t, s.y)
    assert 6e-3 < y.std() < 12e-3 and abs(y.mean()) < 1e-3


def test_modulated_generators(logic_sim):
    s = run("X1 a 0 AMGEN F=1Meg Fm=100k Depth=0.5\nX2 b 0 FMGEN F=1Meg Dev=100k Fm=100k\n"
            ".tran 0 50u 0 10n", "AMGEN", "FMGEN")
    a, b = ([tone(s[n], f, 0) for f in (1e6, 1.1e6, 1.2e6)] for n in ("v(a)", "v(b)"))
    assert a == pytest.approx([1, 0.25, 0], abs=0.01)
    assert b == pytest.approx([0.765, 0.44, 0.115], abs=0.01)           # Bessel functions of 1


def test_loads(logic_sim):
    s = run("V1 a 0 PWL(0 0 1m 20)\nX1 a 0 CPLOAD P=10 Vmin=4\n.tran 0 1m 0 1u", "CPLOAD")
    volts, amps = s["v(a)"], s["i(v1)"]
    for time in (0.3e-3, 0.9e-3):
        assert -at(amps, time) * at(volts, time) == pytest.approx(10, rel=0.005)
    assert -at(amps, 0.1e-3) == pytest.approx(10 * 2 / 16, rel=0.005)
    s = run("V1 a 0 5\nX1 a 0 LOADSTEP I1=0.2 I2=2 F=1k Duty=0.3\n.tran 0 2m 0 1u", "LOADSTEP")["i(v1)"]
    assert [-at(s, t) for t in (0.5e-3, 0.8e-3, 1.5e-3, 1.9e-3)] \
        == pytest.approx([0.2, 2, 0.2, 2], rel=0.01)


def width(signal, low, high=None):
    """The time above a level."""
    above = signal.t[signal.y > low]
    return above[-1] - above[0]


def test_electrostatic_discharge(logic_sim):
    for name, peak, tau in (("ESD_IEC kV=8", 8000 / 332, 332 * 150e-12),
                            ("ESD_HBM kV=2", 2000 / 1502, 150.2e-9)):
        s = run(f"X1 a 0 {name}\nR1 a 0 2\n.tran 0 600n 0 0.2n", name.split()[0])["v(a)"]
        assert s.y.max() / 2 == pytest.approx(peak, rel=0.03)
        start = s.t[np.argmax(s.y)]
        assert at(s, start + tau) / s.y.max() == pytest.approx(np.exp(-1), rel=0.03)


def test_surge(logic_sim):
    """1.2/50 µs and 1 kV while open, 8/20 µs and 500 A into a short."""
    volts = run("X1 a 0 SURGEGEN kV=1\nR1 a 0 1Meg\n.tran 0 200u 0 20n", "SURGEGEN")["v(a)"]
    amps = run("X1 a 0 SURGEGEN kV=1\nR1 a 0 1m\n.tran 0 100u 0 20n", "SURGEGEN")["v(a)"]
    top = volts.y.max()
    assert top == pytest.approx(1000, rel=0.03)
    front = 1.67 * (crossings(volts, 0.9 * top)[0] - crossings(volts, 0.3 * top)[0])
    assert front == pytest.approx(1.2e-6, rel=0.3)
    assert width(volts, top / 2) == pytest.approx(50e-6, rel=0.2)
    top = amps.y.max()
    assert top * 1e3 == pytest.approx(500, rel=0.1)
    front = 1.25 * (crossings(amps, 0.9 * top)[0] - crossings(amps, 0.1 * top)[0])
    assert front == pytest.approx(8e-6, rel=0.2)
    assert width(amps, top / 2) * 1.18 == pytest.approx(20e-6, rel=0.2)


@pytest.mark.parametrize("name, base, top, ohms, rise, fall", [
    ("ISO7637_1", 0, -100, 10, 1e-6, 2e-3), ("ISO7637_2A", 13.5, 63.5, 2, 1e-6, 50e-6),
    ("LOADDUMP", 13.5, 87, 2, 10e-3, 400e-3)])
def test_pulses_of_cars(logic_sim, name, base, top, ohms, rise, fall):
    stop = 12 * rise + 1.4 * fall + (10e-3 if fall > 0.1 else 100e-6)
    step = rise / 20 if fall < 1e-3 else stop / 20000
    open_, loaded = (run(f"X1 a 0 {name}\nR1 a 0 {load}\n.tran 0 {stop} 0 {step}", name)["v(a)"]
                     for load in ("1Meg", ohms))
    extreme = open_.y.max() if top > base else open_.y.min()
    assert extreme == pytest.approx(top, rel=0.03)
    assert np.abs(loaded.y).max() == pytest.approx(abs(extreme) / 2, rel=0.01)
    left = np.abs(open_.y - base) > 0.1 * abs(top - base)
    assert np.ptp(open_.t[left]) == pytest.approx(fall, rel=0.12)


def test_crank(logic_sim):
    s = run("X1 a 0 CRANK\nR1 a 0 100\n.tran 0 1.4 0 1m", "CRANK")["v(a)"]
    assert [at(s, t) for t in (5e-3, 20e-3, 0.5, 1.35)] == pytest.approx([12, 4.5, 6.5, 12], abs=0.05)


def db(net, node, frequency, model):
    return 20 * np.log10(level(net, node, frequency, model) + 1e-12)


@pytest.mark.parametrize("name, points", [
    ("RFLOWPASS", {1e7: 0, 1e8: -3.01, 2e8: -30.1}), ("RFHIGHPASS", {1e9: 0, 1e8: -3.01, 5e7: -30.1}),
    ("RFBANDPASS", {1e8: 0, 1.1049876e8: -3.01, 0.9049876e8: -3.01, 2e8: -52.5}),
    ("RFBANDSTOP", {1e7: 0, 1.1049876e8: -3.01, 0.9049876e8: -3.01, 1e9: 0})])
def test_radio_filters(name, points):
    for f, wanted in points.items():
        assert db(f"X1 a b {name}\nR1 b 0 50", "b", f, name) == pytest.approx(wanted, abs=0.1), f
    if name == "RFBANDSTOP":
        assert db(f"X1 a b {name}\nR1 b 0 50", "b", 1e8, name) < -60


def test_bias_tee():
    net = "X1 r d a BIASTEE\nR1 r 0 50\nR2 d 0 1"
    assert db(net, "r", 1e8, "BIASTEE") == pytest.approx(0, abs=0.02)
    assert db(net, "d", 1e8, "BIASTEE") < -70


def test_lines_for_one_frequency():
    # 100 ohm look like 50 ohm behind a quarter of a wave with 70.7 ohm
    assert level("X1 a b QWAVE\nR1 b 0 100", "a", 1e8, "QWAVE") == pytest.approx(1, abs=0.001)
    assert level("X1 a STUB_OPEN", "a", 1e8, "STUB_OPEN") < 0.001
    assert level("X1 a STUB_SHORT", "a", 1e8, "STUB_SHORT") == pytest.approx(2, abs=0.001)
    y = np.asarray(run("V1 s 0 AC 2\nR1 s a 50\nX1 a b PHASESHIFT Deg=45\nR2 b 0 50\n"
                       ".ac lin 1 100Meg 100Meg",
                       "PHASESHIFT")["v(b)"].y)[0]
    assert np.degrees(np.angle(y)) == pytest.approx(-45, abs=0.1)
    assert abs(y) == pytest.approx(1, abs=0.001)


def test_splitters_and_hybrids():
    half = 0.5**0.5
    for name, outs in {"WILKINSON": (1, half, half), "RESSPLIT": (1, 0.5, 0.5)}.items():
        net = f"X1 a b c {name}\nR2 b 0 50\nR3 c 0 50"
        assert [level(net, n, 1e8, name) for n in "abc"] == pytest.approx(outs, abs=0.001)
    net = "X1 b a c WILKINSON\nR2 b 0 50\nR3 c 0 50"
    assert level(net, "c", 1e8, "WILKINSON") < 0.001
    rest = "\nR2 b 0 50\nR3 c 0 50\nR4 d 0 50"
    for name, outs in {"BRANCHLINE": (1, half, half, 0), "RATRACE": (1, half, half, 0)}.items():
        assert [level(f"X1 a b c d {name}{rest}", n, 1e8, name) for n in "abcd"] \
            == pytest.approx(outs, abs=0.002), name
    found = run(f"V1 s 0 AC 2\nR1 s a 50\nX1 a b c d BRANCHLINE{rest}\nX2 d2 b2 c2 a RATRACE\n"
                "R5 b2 0 50\n"
                "R6 c2 0 50\nR7 d2 0 50\n.ac lin 1 100Meg 100Meg", "BRANCHLINE", "RATRACE")

    def angle(one, other):
        y = np.asarray(found[f"v({one})"].y)[0] / np.asarray(found[f"v({other})"].y)[0]
        return np.degrees(np.angle(y))
    assert angle("c", "b") == pytest.approx(-90, abs=0.2)
    assert abs(angle("b2", "c2")) == pytest.approx(180, abs=0.2)


def test_radio_switch():
    for ctl, on, off in ((0, "b", "c"), (3.3, "c", "b")):
        net = f"Vc ctl 0 {ctl}\nX1 a b c ctl RFSWITCH\nR2 b 0 50\nR3 c 0 50"
        assert db(net, on, 1e8, "RFSWITCH") == pytest.approx(-0.17, abs=0.02)
        assert db(net, off, 1e8, "RFSWITCH") < -45


def test_log_detector(logic_sim):
    for dbm in (-60, -20, 10):
        s = run(f"X1 a 0 RFGEN dBm={dbm} F=100Meg\nX2 a o LOGDET\n.tran 0 1.5u 0 0.2n",
                "RFGEN", "LOGDET")["v(o)"]
        assert at(s, 1.45e-6) == pytest.approx(0.025 * (dbm + 84), abs=0.01)


def test_quadrature_modulation(logic_sim):
    """Both signals come back from one carrier."""
    s = run("Vi i 0 SIN(0 1 1Meg)\nVq q 0 0.5\nX1 i q a IQMOD\nX2 a x y IQDEMOD\n.tran 0 3u 0 0.5n",
            "IQMOD", "IQDEMOD")
    assert tone(s["v(x)"], 1e6, 1e-6) == pytest.approx(1, abs=0.03)
    assert mean(s["v(y)"], 1e-6) == pytest.approx(0.5, abs=0.02)
    assert tone(s["v(y)"], 1e6, 1e-6) < 0.02


CABLES = {"RG214": (50, 7), "RG400": (50, 14), "RG188": (50, 29), "RG196": (50, 46), "RG62": (93, 8.9),
          "RG217": (50, 4.6), "RG218": (50, 3.1), "RG402": (50, 11.5), "RG405": (50, 19),
          "LMR300": (50, 6.6), "LMR500": (50, 3.4), "LMR900": (50, 1.8), "LMR1200": (50, 1.35),
          "AIRCELL5": (50, 11.9), "AIRCELL7": (50, 6.6), "AIRCOM": (50, 3.8), "H2000": (50, 3.9),
          "ECOFLEX15": (50, 2.8), "LDF4": (50, 2.2), "LDF5": (50, 1.2), "CAT5": (100, 27),
          "CAT8": (100, 17.5), "USB2": (90, 60), "RS485": (120, 20), "CANBUS": (120, 22),
          "PROFIBUS": (150, 11), "PHONE": (120, 30)}


@pytest.mark.parametrize("name", CABLES)
def test_cables(name):
    ohms, loss = CABLES[name]
    length = 10 if loss > 20 else 50
    s = run(f"V1 s 0 0 AC 2\nR1 s a {ohms}\nX1 a 0 b 0 {name} Len={length}\nR2 b 0 {ohms}\n"
            ".ac lin 1 100Meg 100Meg", name)
    assert -20 * np.log10(abs(s["v(b)"].y[0])) == pytest.approx(loss * length / 100, rel=0.03)
    assert abs(s["v(a)"].y[0]) == pytest.approx(1, abs=0.001)
