"""The blocks for signals and control, and the small everyday parts of blocks.lib."""

import numpy as np
import pytest
from test_chips import at, crossings, mean
from test_library import run

from simplespice.library import library


def test_arithmetic(logic_sim):
    s = run("Va a 0 PWL(0 -2 1m 2)\nVb b 0 0.5\nX1 a o1 GAIN K=3 Offset=1\n"
            "X2 a b 0 o2 SUM Ka=1 Kb=-2 Kc=1\n"
            "X3 a b o3 MULT K=10\nX4 a b o4 DIVIDE\nX5 a o5 LIMIT Lo=-1 Hi=0.5\nX6 a o6 ABSVAL\n"
            ".tran 0 1m 0 5u",
            "GAIN", "SUM", "MULT", "DIVIDE", "LIMIT", "ABSVAL")
    for time in (0.1e-3, 0.4e-3, 0.9e-3):
        a = at(s["v(a)"], time)
        wanted = (3 * a + 1, a - 1, 5 * a, 2 * a, min(max(a, -1), 0.5), abs(a))
        for k, value in enumerate(wanted, 1):
            assert at(s[f"v(o{k})"], time) == pytest.approx(value, abs=0.01), k


def test_integrator(logic_sim):
    s = run("Vi i 0 PULSE(1 -1 6m 1u 1u 100m)\nX1 i o INTEG K=1k Lo=-1 Hi=4 Start=1\n"
            ".tran 0 14m 0 10u", "INTEG")
    out = s["v(o)"]
    assert at(out, 0) == pytest.approx(1, abs=0.01)
    assert at(out, 2e-3) == pytest.approx(3, abs=0.02)
    assert at(out, 5e-3) == pytest.approx(4, abs=0.02)
    assert at(out, 8e-3) == pytest.approx(2, abs=0.05)      # leaves the limit at once
    assert at(out, 13e-3) == pytest.approx(-1, abs=0.02)


def test_pid_controller(logic_sim):
    """It removes the error of a slow system, and does not wind up at its limit."""
    s = run("Vr r 0 PWL(0 0 1u 2)\nX1 r y u PID Kp=5 Ki=1k Kd=0 Lo=0 Hi=5\nR1 u y 1k\nC1 y 0 1u\n"
            "Rl y 0 10k\n"
            ".tran 0 30m 0 20u", "PID")
    assert s["v(u)"].y.max() == pytest.approx(5, abs=0.01)
    assert at(s["v(y)"], 30e-3) == pytest.approx(2, abs=0.01)
    assert s["v(y)"].y.max() < 2.3
    s = run("Vr r 0 PWL(0 0 1m 0 2m 1)\nX1 r 0 u PID Kp=0 Ki=0 Kd=1m Lo=-5 Hi=5 Tf=10u\n"
            ".tran 0 2m 0 2u", "PID")
    assert at(s["v(u)"], 1.8e-3) == pytest.approx(1, rel=0.02)


@pytest.mark.parametrize("name, gains", [
    ("LOWPASS F=1k", (1, 0.707, 0.01)), ("HIGHPASS F=1k", (0.01, 0.707, 1)),
    ("BANDPASS F=1k Q=5", (0.0202, 1, 0.0202))])
def test_filters(logic_sim, name, gains):
    model = name.split()[0]
    for f, gain in zip((100, 1e3, 1e4), gains, strict=True):
        s = run(f"Vi i 0 SIN(0 1 {f})\nX1 i o {name}\n.tran 0 {17 / f + 0.01} {14 / f + 0.01} "
                f"{1 / f / 200}", model)
        assert np.ptp(s["v(o)"].y) / 2 == pytest.approx(gain, rel=0.03, abs=0.001)


def test_delay(logic_sim):
    s = run("Vi i 0 SIN(0 1 1k 0.1m)\nX1 i o DELAYLINE Td=0.3m\n.tran 0 3m 0 2u", "DELAYLINE")
    for time in (1e-3, 1.7e-3, 2.4e-3):
        assert at(s["v(o)"], time) == pytest.approx(at(s["v(i)"], time - 0.3e-3), abs=0.01)


def test_rms_and_power(logic_sim):
    s = run("Vi i 0 SIN(2 10 50)\nX1 i r a RMS Tau=50m\nVm m 0 SIN(0 325.27 50)\n"
            "X2 m x m 0 p q POWERMETER Tau=50m\nR1 x y 40\nL1 y 0 95.5m\n"
            ".tran 0 500m 0 100u", "RMS", "POWERMETER")
    assert mean(s["v(r)"], 0.4) == pytest.approx(np.sqrt(4 + 50), rel=0.01)
    assert mean(s["v(a)"], 0.4) == pytest.approx(2, rel=0.02)
    # 230 V at 40 ohm + j30 ohm: 4.6 A
    assert mean(s["v(p)"], 0.4) == pytest.approx(846, rel=0.015)
    assert mean(s["v(q)"], 0.4) == pytest.approx(1058, rel=0.015)


def test_oscillator(logic_sim):
    s = run("Vc c 0 PWL(0 0 5m 0 5.001m 3)\nX1 c a b VCO F0=2k Kf=1k Amp=2 Offset=1\n"
            ".tran 0 10m 0 5u", "VCO")
    ups = crossings(s["v(a)"], 1)
    assert np.diff(ups[ups < 4.9e-3]).mean() == pytest.approx(1 / 2000, rel=0.002)
    assert np.diff(ups[ups > 5.3e-3]).mean() == pytest.approx(1 / 5000, rel=0.002)
    for signal in (s["v(a)"], s["v(b)"]):
        assert signal.y.max() == pytest.approx(3, abs=0.02)
        assert signal.y.min() == pytest.approx(-1, abs=0.02)


def test_three_phases(logic_sim):
    s = run("X1 a b c 0 THREEPHASE\nR1 a s 100\nR2 b s 100\nR3 c s 100\n.tran 0 40m 0 50u", "THREEPHASE")
    for name in "abc":
        assert s[f"v({name})"].y.max() == pytest.approx(325.2, rel=0.002)
    assert abs(s["v(s)"].y).max() < 0.1
    a, b, c = (crossings(s[f"v({name})"], 0) for name in "abc")
    assert (b[-1] - a[-1]) % 0.02 == pytest.approx(0.02 / 3, abs=2e-5)
    assert (c[-1] - b[-1]) % 0.02 == pytest.approx(0.02 / 3, abs=2e-5)


def test_converters(logic_sim):
    """Analog to digital and back: right to one step."""
    bits = " ".join(f"d{k}" for k in range(8))
    s = run(f"Vi i 0 PWL(0 -0.1 100u 2.6)\nVr r 0 2.5\nVc c 0 PULSE(0 5 2u 10n 10n 2u 5u)\n"
            f"X1 i r c {bits} ADC8\n"
            f"X2 {bits} r o DAC8 Tset=0.5u\n.tran 0 100u 0 20n", "ADC8", "DAC8")
    for n in range(19):
        taken, read = (2 + 5 * n) * 1e-6, (6.5 + 5 * n) * 1e-6
        number = min(max(np.floor(at(s["v(i)"], taken) / 2.5 * 256), 0), 255)
        found = sum(2**k * (at(s[f"v(d{k})"], read) > 2.5) for k in range(8))
        assert abs(found - number) <= 1, n
        assert at(s["v(o)"], read) == pytest.approx(found / 256 * 2.5, abs=0.006)


def test_sample_and_hold_block(logic_sim):
    s = run("Vi i 0 SIN(0 1 1k)\nVc c 0 PULSE(0 5 100u 0.1u 0.1u 50u 200u)\nX1 i c o SAMPLEHOLD\n"
            ".tran 0 1m 0 1u",
            "SAMPLEHOLD")
    assert at(s["v(o)"], 130e-6) == pytest.approx(at(s["v(i)"], 130e-6), abs=0.01)
    assert at(s["v(o)"], 290e-6) == pytest.approx(at(s["v(i)"], 150e-6), abs=0.01)


def test_dead_time(logic_sim):
    s = run("Vi i 0 PULSE(0 5 1u 1n 1n 2u 4u)\nX1 i h l DEADTIME Td=300n\n.tran 0 9u 0 2n", "DEADTIME")
    high, low = s["v(h)"], s["v(l)"]
    t = np.linspace(0.5e-6, 9e-6, 5000)
    assert not np.any((np.interp(t, high.t, high.y) > 2.5) & (np.interp(t, low.t, low.y) > 2.5))
    assert crossings(high, 2.5)[-1] - crossings(s["v(i)"], 2.5)[-1] == pytest.approx(300e-9, abs=15e-9)
    assert at(low, 3.2e-6) < 0.1 and at(low, 3.4e-6) > 4.9


def test_ferrite_bead(logic_sim):
    s = run("Ii 0 a SIN(0 1m 100Meg)\nX1 a 0 FERRITE\nIj 0 b 1\nX2 b 0 FERRITE\n"
            ".tran 0 200n 100n 0.1n", "FERRITE")
    assert np.ptp(s["v(a)"].y) / 2 / 1e-3 == pytest.approx(600, rel=0.05)
    assert at(s["v(b)"], 200e-9) == pytest.approx(0.2, rel=0.01)


def test_common_mode_choke(logic_sim):
    """The current of the line passes, the same voltage on both wires hardly does."""
    s = run("Va a n SIN(0 0.5 10k)\nVb n b SIN(0 0.5 10k)\nVn n 0 SIN(0 1 1Meg)\nX1 a c b d CMCHOKE\n"
            "Rl c d 50\nR1 c 0 100\nR2 d 0 100\n"
            ".tran 0 300u 100u 50n", "CMCHOKE")
    c, d = s["v(c)"], s["v(d)"]
    assert np.ptp(c.y - d.y) / 2 == pytest.approx(1, rel=0.05)
    assert np.ptp(c.y + d.y) / 4 < 0.05


def test_resettable_fuse(logic_sim):
    s = run("Vi a 0 PWL(0 12 100 12 100.01 0.1)\nX1 a b PTCFUSE I=0.5 Tau=2\nVs b c 0\nR1 c 0 26\n"
            "S1 c 0 g 0 SW\nVg g 0 PWL(0 0 30 0 30.01 1 60 1 60.01 0)\n"
            ".model SW SW(Ron=2 Roff=1Meg Vt=0.5)\n"
            ".tran 0 200 0 0.05", "PTCFUSE")
    amps = s["i(vs)"]
    assert at(amps, 29) == pytest.approx(12 / 26.5, rel=0.03)
    assert at(amps, 30.015) > 3
    assert at(amps, 59) < 0.3                               # tripped
    assert at(amps, 200) == pytest.approx(0.1 / 26.4, rel=0.05)     # cooled down


def test_neon_lamp(logic_sim):
    s = run("Vi a 0 SIN(0 325 50)\nR1 a b 150k\nX1 b 0 NEON\n.tran 0 40m 0 20u", "NEON")
    out = s["v(b)"]
    assert out.y.max() == pytest.approx(90, abs=3)
    assert at(out, 5e-3) == pytest.approx(62, abs=3) and at(out, 15e-3) == pytest.approx(-62, abs=3)


@pytest.mark.parametrize("name, common", [("SEG7_CC", 0), ("SEG7_CA", 5)])
def test_seven_segments(logic_sim, name, common):
    pins = " ".join(f"s{k}" for k in range(8))
    drive = "\n".join(f"R{k} s{k} d{k} 310\nV{k} d{k} 0 {5 if k % 2 else 0}" for k in range(8))
    s = run(f"{drive}\nVc com 0 {common}\nX1 {pins} com {name}\n.tran 0 1m", name)
    for k in range(8):
        lit = bool(k % 2) == (common == 0)
        wanted = 1.9 if lit else abs(5 * (k % 2) - common)
        assert abs(at(s[f"v(s{k})"], 1e-3) - common) == pytest.approx(wanted, abs=0.06)


def test_every_category_has_a_button():
    from simplespice.app import BUTTONS

    shown = {name for _, names in BUTTONS for name in ((names,) if isinstance(names, str) else names)}
    for category, parts in library().categories.items():
        assert category in shown or any(p.id in shown for p in parts), category
