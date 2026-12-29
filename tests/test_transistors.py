"""The second group of transistors, and the parts for radio frequencies that came with them."""

import re

import numpy as np
import pytest

from simplespice.library import library
from simplespice.simulate import simulate


def run(net, *parts):
    result = simulate("test\n" + net + "\n" + library().models_for(list(parts)) + "\n.end")
    return {s.name.lower(): s for s in result.signals}


def last(signal):
    return float(signal.y[-1])


MOSFETS = ("FDV301N FDN335N AO3416 NTD3055L104 CSD18534Q5A CSD19531KCS FQP13N10 IRFP240 IRF1404 IRF3710 "
           "IRFB4110 IRFB4227 IRFP4668 IRFP260N IRL540N IRLR7843 IRLML0030 BSS127 BSS138N BSP296N "
           "FDV304P FDN304P AO3415A CSD25404Q3 AO4407A FQP47P06 IRF9640 IRF5210 IRLML2244 "
           "BSP171P").split()


@pytest.mark.parametrize("name", MOSFETS)
def test_mosfet(name):
    part = library().parts[name]
    sign = -1 if part.symbol == "pmos" else 1
    gate = float(re.search(r"at ([\d.]+) V", part.info).group(1))
    current = part.specs["ID"] * 0.2
    on = run(f"V1 g 0 {sign * gate}\nI1 0 d {sign * current}\nM1 d g 0 0 {name}\n.tran 1u", name)
    assert sign * last(on["v(d)"]) / current == pytest.approx(part.specs["RDSon"], rel=0.2)
    off = run(f"V1 d 0 {sign * part.specs['VDS'] * 0.8}\nM1 d 0 0 0 {name}\n.tran 1u", name)
    assert abs(last(off["i(v1)"])) < 1e-4


@pytest.mark.parametrize("name, sign, volts, current, gain", [
    ("MJE15032", 1, 5, 1, 127), ("MJE15033", -1, 5, 1, 88), ("MJL4281A", 1, 5, 3, 155),
    ("MJL4302A", -1, 5, 1, 118), ("NJW0281", 1, 5, 5, 112), ("NSS40300MZ4", -1, 1, 1, 225),
    ("NSS60601MZ4", 1, 2, 1, 200), ("TIP35C", 1, 4, 5, 105), ("TIP36C", -1, 4, 5, 90),
    ("BD787", 1, 1, 1, 110), ("BD788", -1, 1, 1, 40), ("2SC3646", 1, 5, 0.1, 205),
    ("MMBT2369A", 1, 1, 0.01, 100), ("MMBT5087", -1, 5, 1e-3, 380), ("MMBT6517", 1, 10, 0.01, 73),
    ("BC859", -1, 5, 2e-3, 500), ("BC635", 1, 2, 0.15, 150)])
def test_bipolar_gain(name, sign, volts, current, gain):
    found = run(f"I1 0 b {sign * current / gain}\nV1 c 0 {sign * volts}\nV2 c cc 0\nQ1 cc b 0 {name}\n"
                ".tran 1u", name)
    assert sign * last(found["i(v2)"]) == pytest.approx(current, rel=0.25)


@pytest.mark.parametrize("name, sign", [("MJD122", 1), ("MJD127", -1)])
def test_darlington(name, sign):
    found = run(f"V1 s 0 {sign * 12}\nR1 s c 10\nI1 0 b {sign * 5e-3}\nX1 c b 0 {name}\n.tran 100u",
                name)
    assert 0.5 < sign * last(found["v(c)"]) < 1.2


@pytest.mark.parametrize("name, volts, current", [
    ("BSP149", 0.1, 0.1 / 1.7), ("BSS139", 0.1, 0.1 / 12.5), ("BF999", 10, 0.01)])
def test_depletion_mosfet_conducts_without_gate_voltage(name, volts, current):
    net = f"V1 d 0 {volts}\nV2 g 0 {{}}\nM1 d g 0 0 {name}\n.tran 1u"
    assert -last(run(net.format(0), name)["i(v1)"]) == pytest.approx(current, rel=0.2)
    assert abs(last(run(net.format(-3), name)["i(v1)"])) < 1e-6


def amplifier(name, volts, current, frequency):
    """The gain of an RF transistor between 50 Ω and 50 Ω, in dB."""
    found = run(f"Vc vc 0 {volts + 0.85}\nLc vc c 1\nQ1 c b e {name}\nIe e 0 {current}\nCe e 0 1\n"
                "Lb b 0 1\nV1 s 0 AC 2\nR1 s x 50\nC1 x b 1\nC2 c o 1\nR2 o 0 50\n"
                f".ac lin 1 {frequency} {frequency}", name)
    return 20 * np.log10(abs(np.asarray(found["v(o)"].y))[0])


@pytest.mark.parametrize("name, volts, current, frequency, gain", [
    ("BFR92P", 8, 0.015, 9e8, 13), ("BFR93A", 8, 0.03, 9e8, 12.5), ("BFR182", 8, 0.01, 9e8, 15),
    ("BFR193", 8, 0.03, 1.8e9, 7.5), ("BFP193", 8, 0.03, 9e8, 14.5), ("BFP196", 8, 0.05, 9e8, 13),
    ("BFP405", 2, 0.005, 1.8e9, 18.5), ("BFP420", 2, 0.02, 1.8e9, 17), ("BFP640", 3, 0.03, 9e8, 27.5),
    ("BFP740", 3, 0.025, 1.9e9, 23.5), ("BFR360F", 3, 0.015, 1.8e9, 13), ("2SC5488A", 5, 0.02, 1e9, 12)])
def test_rf_transistor(name, volts, current, frequency, gain):
    # the inductance of the package is left out, it costs up to 2 dB
    assert gain - 1.2 < amplifier(name, volts, current, frequency) < gain + 2.2


def test_second_gate_sets_the_gain():
    def gm(volts):
        found = run(f"V1 v 0 8\nL1 v d 1\nV2 g 0 DC 0.02 AC 1\nV3 q 0 0\nC1 d q 1\nV4 g2 0 {volts}\n"
                    "X1 d g2 g 0 BF998\n.ac lin 1 45Meg 45Meg", "BF998")
        return abs(np.asarray(found["i(v3)"].y))[0]
    assert gm(4) == pytest.approx(0.024, rel=0.2)
    assert gm(4) / gm(-0.5) > 10


@pytest.mark.parametrize("name, current", [("2SK932", 0.015), ("MMBF4416A", 0.01)])
def test_jfet(name, current):
    found = run(f"V1 d 0 8\nJ1 d 0 0 {name}\n.tran 1u", name)
    assert -last(found["i(v1)"]) == pytest.approx(current, rel=0.12)


@pytest.mark.parametrize("name, volts, farads", [
    ("BB535", 1, 18.7e-12), ("BB535", 25, 2.24e-12), ("BB639", 1, 38.3e-12), ("BB639", 25, 2.85e-12)])
def test_varactor(name, volts, farads):
    found = run(f"V1 a 0 DC {volts} AC 1\nD1 0 a {name}\n.ac lin 1 1Meg 1Meg", name)
    assert abs(np.asarray(found["i(v1)"].y)[0]) / (2 * np.pi * 1e6) == pytest.approx(farads, rel=0.04)


@pytest.mark.parametrize("name, gains", [
    ("TRF37B73", (15.5, 14.5, 11.5)), ("TRF37C73", (18.5, 17.5, 11)), ("TRF37D73", (22, 19.5, 10))])
def test_gain_blocks(name, gains):
    found = run("V9 s 0 AC 2\nR9 s a 50\nVc c 0 3.3\nL1 c o 10u\nC1 a i 1u\nC2 o q 1u\n"
                f"X1 i 0 o 0 c {name}\nR2 q 0 50\n.ac dec 60 100Meg 10G", name)["v(q)"]
    size = 20 * np.log10(np.abs(np.asarray(found.y)))
    low, middle, high = np.interp(np.log10([4e8, 2e9, 6e9]), np.log10(found.t), size)
    assert (low, middle) == pytest.approx(gains[:2], abs=0.5)
    assert high == pytest.approx(gains[2], abs=2.7)


@pytest.mark.parametrize("name, supply, gain, rf, bandwidth", [
    ("OPA694", 5, 2, 402, 690e6), ("OPA859", 2.5, 1.0001, 1, 900e6), ("OPA818", 5, 7, 301, 480e6)])
def test_fast_op_amps(name, supply, gain, rf, bandwidth):
    found = run(f"V1 a 0 AC 1\nVp p 0 {supply}\nVn n 0 -{supply}\nX1 a m p n o {name}\n"
                f"Rf o m {rf}\nRg m 0 {rf / (gain - 1)}\nRl o 0 200\n.ac dec 40 1Meg 10G", name)["v(o)"]
    size = np.abs(np.asarray(found.y))
    assert size[0] == pytest.approx(gain, rel=0.01)
    assert found.t[np.argmax(size < size[0] / 2**0.5)] == pytest.approx(bandwidth, rel=0.12)
