"""Radio-frequency parts: varactors, PIN diodes, fast amplifiers, LVDS and the 50 Ω blocks."""

import numpy as np
import pytest

from simplespice.library import library
from simplespice.simulate import simulate


def run(net, *parts):
    result = simulate("test\n" + net + "\n" + library().models_for(list(parts)) + "\n.end")
    return {s.name.lower(): s for s in result.signals}


def level(net, node, frequency, *parts):
    """The size of a voltage at one frequency, with a generator of 1 V behind 50 Ω at a."""
    found = run(f"V9 s 0 AC 2\nR9 s a 50\n{net}\n.ac lin 1 {frequency} {frequency}", *parts)
    return float(np.abs(np.asarray(found[f"v({node})"].y))[0])


def tone(signal, frequency, start):
    """The amplitude of one frequency in whole periods from start on."""
    stop = start + int((signal.t[-1] - start) * frequency + 1e-6) / frequency
    t = np.linspace(start, stop, 20001)[:-1]
    y = np.interp(t, signal.t, signal.y)
    return 2 * abs(np.mean(y * np.exp(-2j * np.pi * frequency * t)))


@pytest.mark.parametrize("name, volts, farads", [
    ("VARACTOR", 4, 15e-12), ("MMBV105G", 3, 10.5e-12), ("MMBV105G", 25, 2.1e-12),
    ("MMBV109", 3, 29e-12), ("MMBV2101", 4, 6.8e-12), ("MMBV2109", 4, 33e-12),
    ("MMBV2109", 30, 13.5e-12), ("MMBD301", 15, 0.9e-12)])
def test_capacitance(name, volts, farads):
    found = run(f"V1 a 0 DC {volts} AC 1\nD1 0 a {name}\n.ac lin 1 1Meg 1Meg", name)
    current = abs(np.asarray(found["i(v1)"].y)[0])
    assert current / (2 * np.pi * 1e6) == pytest.approx(farads, rel=0.04)


@pytest.mark.parametrize("name, ohms", [("PINDIODE", 1.0), ("MMBV3401", 0.34), ("MMBV3700", 0.7)])
def test_pin_diode_is_a_resistor_that_current_sets(name, ohms):
    def at(current):
        found = run(f"I1 0 a DC {current} AC 1\nR1 a 0 1Meg\nX1 a 0 {name}\n.ac lin 1 100Meg 100Meg",
                    name)
        return abs(np.asarray(found["v(a)"].y)[0])
    assert at("10m") == pytest.approx(ohms, rel=0.05)
    assert at("1m") > 4 * ohms
    assert at("0") > 1000


@pytest.mark.parametrize("name, gain, rf, supply, bandwidth", [
    ("OPA656", 10, 453, 5, 23e6), ("LMH6702", 2, 237, 5, 1.7e9), ("THS3001", 2, 680, 15, 385e6),
    ("THS3091", 2, 1210, 15, 305e6)])
def test_fast_op_amps(name, gain, rf, supply, bandwidth):
    found = run(f"V1 a 0 AC 1\nVp p 0 {supply}\nVn n 0 -{supply}\nX1 a m p n o {name}\n"
                f"Rf o m {rf}\nRg m 0 {rf / (gain - 1)}\nRl o 0 200\n.ac dec 40 1Meg 10G", name)["v(o)"]
    size = np.abs(np.asarray(found.y))
    assert size[0] == pytest.approx(gain, rel=0.01)
    assert found.t[np.argmax(size < size[0] / 2**0.5)] == pytest.approx(bandwidth, rel=0.12)


def test_buffer_gets_faster_with_its_bandwidth_pin():
    def slower_at(pin):
        found = run(f"V1 a 0 AC 1\nVp p 0 15\nVn n 0 -15\nX1 a p n o {pin} BUF634\nRl o 0 1k\n"
                    ".ac dec 40 1Meg 1G", "BUF634")["v(o)"]
        size = np.abs(np.asarray(found.y))
        return found.t[np.argmax(size < size[0] / 2**0.5)]
    assert slower_at("open") == pytest.approx(30e6, rel=0.1)
    assert slower_at("n") == pytest.approx(180e6, rel=0.1)


def test_lvds_from_driver_to_receiver():
    found = run("Vc c 0 3.3\nV1 d 0 PULSE(0 3.3 5n .3n .3n 5n 10n)\nX1 d c 0 y z SN65LVDS1\n"
                "X2 y z c 0 r SN65LVDT2\nRl r 0 10k\n.tran 0 60n 0 50p", "SN65LVDS1", "SN65LVDT2")
    pair = found["v(y)"].y - np.interp(found["v(y)"].t, found["v(z)"].t, found["v(z)"].y)
    assert pair.max() == pytest.approx(0.36, abs=0.03) and pair.min() == pytest.approx(-0.36, abs=0.03)
    out = found["v(r)"]
    assert np.interp([13e-9, 18e-9], out.t, out.y) == pytest.approx([3.3, 0], abs=0.1)


def test_gain_block():
    net = ("Vc c 0 3.3\nL1 c o 10u\nC1 a i 1u\nC2 o q 1u\nX1 i 0 o {} c TRF37A73\nR2 q 0 50")
    gains = [20 * np.log10(level(net.format(0), "q", f, "TRF37A73")) for f in (4e8, 2e9, 6e9)]
    assert gains == pytest.approx([12.5, 12, 10.5], abs=0.4)
    assert level(net.format("c"), "q", 4e8, "TRF37A73") < 0.01


def test_attenuator_and_amplifier():
    assert 20 * np.log10(level("X1 a b ATTENUATOR dB=6\nR1 b 0 50", "b", 1e8, "ATTENUATOR")) \
        == pytest.approx(-6, abs=0.01)
    assert level("X1 a b ATTENUATOR dB=20\nR1 b 0 50", "a", 1e8, "ATTENUATOR") \
        == pytest.approx(1, abs=0.001)
    assert 20 * np.log10(level("X1 a b RFAMP Gain=15\nR1 b 0 50", "b", 1e6, "RFAMP")) \
        == pytest.approx(15, abs=0.01)


def test_amplifier_compresses_by_1_db_at_p1db():
    found = run("X2 a 0 RFGEN dBm=1 F=100Meg\nX1 a b RFAMP Gain=15 P1dB=15 BW=100G\nR2 b 0 50\n"
                ".tran 0 100n 0 50p", "RFAMP", "RFGEN")["v(b)"]
    assert 10 * np.log10(tone(found, 1e8, 50e-9) ** 2 / 100 * 1000) == pytest.approx(15, abs=0.15)


def test_coupler_tells_the_directions_apart():
    rest = "R2 t 0 {}\nR3 c 0 50\nR4 i 0 50"
    ahead = [level("X1 a t c i COUPLER C=20\n" + rest.format(50), n, 1e8, "COUPLER") for n in "atci"]
    assert ahead == pytest.approx([1, 0.995, 0.1, 0], abs=0.001)
    # a short sends everything back, which shows at the isolated port
    back = level("X1 a t c i COUPLER C=20\n" + rest.format("1u"), "i", 1e8, "COUPLER")
    assert back == pytest.approx(0.0995, abs=0.001)


def test_splitter_and_circulator():
    rest = "\nR2 b 0 50\nR3 c 0 50"
    assert [level("X1 a b c SPLITTER" + rest, n, 1e8, "SPLITTER") for n in "abc"] \
        == pytest.approx([1, 0.707, 0.707], abs=0.001)
    assert level("X1 b a c SPLITTER" + rest, "c", 1e8, "SPLITTER") < 1e-6
    assert [level("X1 a b c CIRCULATOR Loss=0" + rest, n, 1e8, "CIRCULATOR") for n in "abc"] \
        == pytest.approx([1, 1, 0], abs=0.001)


@pytest.mark.parametrize("ratio", [1, 4])
def test_rf_transformer(ratio):
    out = level(f"X1 a 0 b c d RFTRAFO Ratio={ratio}\nR2 b d {50 * ratio}\nE1 q 0 b d 1", "q", 3e7,
                "RFTRAFO")
    assert out == pytest.approx(ratio**0.5, rel=0.01)


def test_antenna_matches_at_its_frequency():
    assert level("X1 a 0 ANTENNA F=433Meg", "a", 433e6, "ANTENNA") == pytest.approx(1, abs=0.01)
    assert level("X1 a 0 ANTENNA F=433Meg", "a", 300e6, "ANTENNA") > 1.5


def test_mixer_gives_sum_and_difference():
    found = run("X2 a 0 RFGEN dBm=-10 F=110Meg\nX3 l 0 RFGEN dBm=7 F=100Meg\nX1 a l i MIXER\n"
                "R2 i 0 50\n.tran 0 1u 0 50p", "MIXER", "RFGEN")["v(i)"]
    sizes = [10 * np.log10(tone(found, f, 0) ** 2 / 100 * 1000 + 1e-12) for f in (10e6, 210e6, 110e6)]
    assert sizes[:2] == pytest.approx([-16, -16], abs=0.2) and sizes[2] < -60
