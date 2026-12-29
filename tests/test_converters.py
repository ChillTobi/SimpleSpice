"""ADCs and DACs: every one is read or written the way its datasheet says."""

import numpy as np
import pytest
from test_chips import at, crossings, mean
from test_library import run

MASTER = "Xm cs sck mo so d v SPIMASTER"
PAIR, RAIL = "i 0 r sck so cs vcc 0", "i sck so cs vcc 0"


@pytest.mark.parametrize("name, pins, clock, frame, bits, spare", [
    ("ADC0831", PAIR, 200e3, 11, 8, 1), ("ADS7816", PAIR, 2e6, 16, 12, 1),
    ("ADS7822", PAIR, 1e6, 16, 12, 1),
    ("MCP3201", PAIR, 1e6, 16, 12, 1), ("ADS8320", PAIR, 2e6, 24, 16, 2),
    ("ADC081S101", RAIL, 10e6, 16, 8, 4),
    ("ADC101S101", RAIL, 10e6, 16, 10, 2), ("ADC121S101", RAIL, 10e6, 16, 12, 0),
    ("ADS7886", RAIL, 10e6, 16, 12, 0)])
def test_serial_adc(logic_sim, name, pins, clock, frame, bits, spare):
    """A step at the input between the frames, the answer is right to one step."""
    every = (frame + 6) / clock
    levels = (0.3, 3.71, 2.0)
    steps = " ".join(f"{(n + 0.95) * every} {levels[n]} {(n + 0.96) * every} "
    f"{levels[n + 1]}" for n in range(2))
    s = run(f"V1 vcc 0 5\nVr r 0 4\nVd d 0 0\nVi i 0 PWL(0 {levels[0]} {steps})\n"
            f"{MASTER} Bits={frame} F={clock} "
            f"Every={every} Rbits={bits} Rshift={spare} VCC=5 Start={0.2 / clock}\nX1 {pins} {name}\n"
            f".tran {3 * every}", name, "SPIMASTER")
    full = 4 if pins == PAIR else 5
    for n, level in enumerate(levels):
        found = at(s["v(v)"], (n + 0.93) * every) * full
        assert found == pytest.approx(level, abs=0.51 * full / 2**bits + 2e-5), n


@pytest.mark.parametrize("name, bits, reference", [("MCP3008", 10, "r "), ("MCP3208", 12, "r "),
                                                   ("ADC128S022", 12, ""), ("ADC122S021", 12, "")])
def test_serial_adc_with_channels(logic_sim, name, bits, reference):
    count = 2 if name == "ADC122S021" else 8
    inputs = " ".join(f"i{k}" for k in range(count))
    volts = "\n".join(f"V{k} i{k} 0 {0.4 + 0.45 * k}" for k in range(count))
    start = name.startswith("MCP")
    frame = 7 + bits if start else 16
    # the channel is counted up by a staircase at DATA
    every = (frame + 6) * 1e-6
    channels = [0, count - 1, 1]
    stairs = " ".join(f"{(n + 0.95) * every} {channels[n] / 8} {(n + 0.96) * every} "
    f"{channels[n + 1] / 8}"
                      for n in range(2))
    word, shift = (3 << (frame - 2), frame - 5) if start else (0, 11)
    s = run(f"V1x vcc 0 5\nVr r 0 4\nVd d 0 PWL(0 0 {stairs})\n{volts}\n"
            f"{MASTER} Bits={frame} Word={word} Dbits=3 "
            f"Dshift={shift} F=1Meg Every={every} Rbits={bits} VCC=5 Start=0.2u\n"
            f"X1 {inputs} {reference}sck mo so cs vcc 0 {name}\n.tran {3 * every}", name, "SPIMASTER")
    full = 4 if start else 5
    for n in range(3):
        # the ADC12xS02x convert the channel that the frame before has chosen
        channel = channels[n] if start else ([0, *channels][n])
        found = at(s["v(v)"], (n + 0.93) * every) * full
        assert found == pytest.approx(0.4 + 0.45 * channel, abs=0.51 * full / 2**bits), n


def test_pair_of_the_mcp3008(logic_sim):
    """Without the single-ended bit it measures between two inputs."""
    others = " ".join("0" for _ in range(6))
    s = run(f"V1 vcc 0 5\nVa a 0 3\nVb b 0 1.2\nVd d 0 0\n{MASTER} Bits=17 Word={1 << 16} Dbits=1 "
            "F=1Meg Every=25u "
            f"Rbits=10 VCC=5 Start=0.2u\nX1 a b {others} vcc sck mo so cs vcc 0 MCP3008\n.tran 25u",
            "MCP3008", "SPIMASTER")
    assert at(s["v(v)"], 23e-6) * 5 == pytest.approx(1.8, abs=0.003)


@pytest.mark.parametrize("name, bits, frame, spare, mode, extra, full, word", [
    ("DAC081S101", 8, 16, 4, 1, "", 5, 0), ("DAC101S101", 10, 16, 2, 1, "", 5, 0),
    ("DAC121S101", 12, 16, 0, 1, "", 5, 0), ("DAC7512", 12, 16, 0, 1, "", 5, 0),
    ("DAC8551", 16, 24, 0, 1, "r ", 4, 0), ("DAC8531", 16, 24, 0, 1, "r ", 4, 0),
    ("TLC5615", 10, 12, 2, 0, "h ", 4, 0), ("TLC5615", 10, 16, 2, 0, "h ", 4, 0),
    ("MCP4921", 12, 16, 0, 0, "h ", 2, 0x3000), ("MCP4921", 12, 16, 0, 0, "h ", 4, 0x1000)])
def test_serial_dac(logic_sim, name, bits, frame, spare, mode, extra, full, word):
    s = run(f"V1 vcc 0 5\nVr r 0 4\nVh h 0 2\nVd d 0 PWL(0 0.21 35u 0.21 35.1u 0.77)\n"
            f"{MASTER} Bits={frame} Mode={mode}"
            f" F=2Meg Every=40u Dbits={bits} Dshift={spare} Word={word} VCC=5\n"
            f"X1 cs sck mo vcc 0 {extra}out {name}\n"
            "Rl out 0 10k\n.tran 80u", name, "SPIMASTER")
    for time, value in ((38e-6, 0.21), (79.9e-6, 0.77)):
        step = full / 2**bits
        assert at(s["v(out)"], time) == pytest.approx(round(value * 2**bits) * step, abs=max(step, 1e-3))
    assert np.interp(5e-6, s["v(out)"].t, s["v(out)"].y) < 0.01


def test_dac_switched_off(logic_sim):
    """PD1 and PD0 disconnect the output, with 1 kOhm to ground."""
    s = run(f"V1 vcc 0 5\nVd d 0 1\n{MASTER} Bits=16 Mode=1 F=2Meg Every=40u Word=4096 VCC=5\n"
            "X1 cs sck mo vcc 0 out DAC7512\nRl vcc out 4k\n.tran 40u", "DAC7512", "SPIMASTER")
    assert at(s["v(out)"], 39e-6) == pytest.approx(1, abs=0.01)


def test_dac7611(logic_sim):
    """1 mV for each step, and nothing before LD goes low."""
    s = run(f"V1 vcc 0 5\nVd d 0 0.5\nVl ld 0 PULSE(5 0 20u 10n 10n 1u)\n"
            "Vc clr 0 PULSE(5 0 40u 10n 10n 1u)\n"
            f"{MASTER} Bits=12 F=2Meg Every=100u VCC=5\nX1 cs sck mo ld clr vcc 0 out DAC7611\n"
            "Rl out 0 10k\n"
            ".tran 60u", "DAC7611", "SPIMASTER")
    assert at(s["v(out)"], 19e-6) < 0.002
    assert at(s["v(out)"], 39e-6) == pytest.approx(2.048, abs=0.001)
    assert at(s["v(out)"], 59e-6) < 0.002


@pytest.mark.parametrize("name, bits, mode, word", [("DAC7811", 12, 1, 0x1000), ("DAC8811", 16, 0, 0)])
def test_multiplying_dac(logic_sim, name, bits, mode, word):
    s = run(f"V1 vcc 0 5\nVp p 0 15\nVn n 0 -15\nVr r 0 10\nVd d 0 0.3\n"
            f"{MASTER} Bits=16 Mode={mode} F=2Meg Every=40u "
            f"Dbits={bits} Word={word} VCC=5\nX1 cs sck mo vcc 0 r out m {name}\nX2 0 m p n out OPA192\n"
            "Cf m out 10p\n.tran 30u", name, "SPIMASTER", "OPA192")
    assert at(s["v(out)"], 30e-6) == pytest.approx(-3, abs=0.003)


def test_tlc7524(logic_sim):
    """Parallel: it follows while CS and WR are low, and keeps the number afterwards."""
    s = run("V1 vcc 0 5\nVp p 0 15\nVn n 0 -15\nVr r 0 10\nVb b 0 PULSE(0 5 1u 10n 10n 10u)\n"
            "Vw wr 0 PULSE(0 5 5u 10n 10n 10u)\nX1 b 0 b 0 0 0 0 b 0 wr vcc 0 r out m 0 TLC7524\n"
            "X2 0 m p n out OPA192\nCf m out 10p\n.tran 20u", "TLC7524", "OPA192")
    for time, wanted in ((0.9e-6, 0), (4.5e-6, 161), (14e-6, 161), (19e-6, 0)):
        assert at(s["v(out)"], time) == pytest.approx(-wanted / 25.6, abs=0.02)


def test_dac0808(logic_sim):
    """The datasheet's circuit: 2 mA and an op-amp give 0 V to 9.96 V."""
    s = run("V1 vcc 0 5\nVe vee 0 -15\nVp p 0 15\nVr r 0 10\nRr r rp 5k\n"
            "Vb b 0 PULSE(0 5 5u 10n 10n 10u)\n"
            "X1 b b b b b b b b rp 0 vcc vee 0 io DAC0808\nX2 0 io p vee out OPA192\nRf io out 5k\n"
            "Cf io out 5p\n"
            ".tran 10u", "DAC0808", "OPA192")
    assert at(s["v(out)"], 4.9e-6) == pytest.approx(0, abs=0.02)
    assert at(s["v(out)"], 9.9e-6) == pytest.approx(9.96, abs=0.02)


def number(signals, time, bits=8, high=5):
    return sum(2**k * (at(signals[f"v(d{k})"], time) > high / 2) for k in range(bits))


def test_adc0804(logic_sim):
    """Free running: INTR starts the next conversion. The first one needs a pulse."""
    data = " ".join(f"d{k}" for k in range(8))
    loads = "\n".join(f"R{k} d{k} 0 10k" for k in range(8))
    s = run(f"V1 vcc 0 5\nVi i 0 PWL(0 1.3 0.2m 1.3 0.21m 4.1)\nVs s 0 PULSE(0 1 5u 10n 10n 2u)\n"
            "S1 w 0 s 0 SW\n"
            f"Rw w vcc 10k\n.model SW SW(Ron=10 Roff=1G Vt=0.5)\n"
            f"X1 0 0 w w i 0 h vcc 0 {data} ADC0804\n{loads}\n"
            ".tran 0.6m", "ADC0804")
    assert abs(number(s, 0.13e-3) - 1.3 / 5 * 256) <= 1
    assert abs(number(s, 0.59e-3) - 4.1 / 5 * 256) <= 1
    assert at(s["v(h)"], 0.5e-3) == pytest.approx(2.5, abs=0.01)
    starts = crossings(s["v(w)"], 2.5)
    assert np.diff(starts[1:]).mean() == pytest.approx(108e-6, rel=0.05)


def test_adc0809(logic_sim):
    data = " ".join(f"d{k}" for k in range(8))
    volts = "\n".join(f"V{k} i{k} 0 {0.5 + 0.5 * k}\nR{k} d{k} 0 10k" for k in range(8))
    s = run(f"Vcc vcc 0 5\n{volts}\nVa a 0 PULSE(5 0 150u 1u 1u 1m)\n"
            "Vs s 0 PULSE(0 5 5u 10n 10n 1u 200u)\n"
            f"Vo oe 0 PULSE(0 5 120u 10n 10n 1m)\nX1 {' '.join(f'i{k}' for k in range(8))} a 0 vcc s "
            "s eoc oe vcc 0 "
            f"vcc 0 {data} ADC0809\n.tran 0.32m", "ADC0809")
    assert number(s, 115e-6) == 0                               # the outputs are still open
    assert at(s["v(eoc)"], 50e-6) < 0.1 and at(s["v(eoc)"], 115e-6) > 4.9
    assert abs(number(s, 140e-6) - 3.0 / 5 * 256) <= 1         # channel 5
    assert abs(number(s, 315e-6) - 2.5 / 5 * 256) <= 1         # channel 4


@pytest.mark.parametrize("bits", [10, 12])
def test_ideal_converters(logic_sim, bits):
    data = " ".join(f"d{k}" for k in range(bits))
    s = run(f"Vi i 0 SIN(1.25 1.24 20k)\nVr r 0 2.5\nVc c 0 PULSE(0 5 1u 10n 10n 2u 5u)\n"
            f"X1 i r c {data} ADC{bits}\n"
            f"X2 {data} r o DAC{bits} Tset=0.5u\n.tran 50u", f"ADC{bits}", f"DAC{bits}")
    for n in range(9):
        assert at(s["v(o)"], (5.5 + 5 * n) * 1e-6) == pytest.approx(at(s["v(i)"], (1 + 5 * n) * 1e-6),
                                                                    abs=1.6 * 2.5 / 2**bits + 2e-4)


@pytest.mark.parametrize("bits", [4, 8, 10, 12, 16])
def test_numbers_and_bits(logic_sim, bits):
    """A number becomes bits and a number again, and the bits are the right ones."""
    data = " ".join(f"d{k}" for k in range(bits))
    values = (5, 2**bits - 1, 2 ** (bits - 1), 0, 6)
    steps = " ".join(f"{n}u {values[n - 1]} {n + 0.01}u {values[n]}" for n in range(1, 5))
    s = run(f"Vi i 0 PWL(0 5 {steps})\nX1 i {data} NUM2BITS{bits}\nX2 {data} o BITS2NUM{bits}\n.tran 5u",
            f"NUM2BITS{bits}", f"BITS2NUM{bits}")
    for n, value in enumerate(values):
        assert number(s, (n + 0.9) * 1e-6, bits) == value
        assert at(s["v(o)"], (n + 0.9) * 1e-6) == pytest.approx(value, abs=1e-3)


def test_signed_numbers(logic_sim):
    data = " ".join(f"d{k}" for k in range(8))
    options = "VCC=1 Scale=0.01 Signed=1"
    s = run("Vi i 0 PWL(0 -1.5 1u -1.5 1.01u -0.37 2u -0.37 2.01u 1.5)\n"
            f"X1 i {data} NUM2BITS8 {options}\n"
            f"X2 {data} o BITS2NUM8 {options}\n.tran 3u", "NUM2BITS8", "BITS2NUM8")
    for time, value in ((0.9e-6, -128), (1.9e-6, -37), (2.9e-6, 127)):
        assert number(s, time, high=1) == value % 256
        assert at(s["v(o)"], time) == pytest.approx(value / 100, abs=1e-4)


def test_quantizer(logic_sim):
    s = run("Vi i 0 PWL(0 0 100u 4)\nX1 i o QUANTIZER Bits=3 Vmin=0 Vmax=4 F=100k\n"
            ".tran 100u", "QUANTIZER")
    values = [at(s["v(o)"], (6 + 10 * n) * 1e-6) for n in range(1, 10)]
    assert all(v * 2 == pytest.approx(round(v * 2), abs=1e-3) for v in values)
    assert all(abs(v - at(s["v(i)"], 10e-6 * n)) <= 0.29 for n, v in enumerate(values, 1) if v < 3.4)


def test_delta_sigma_modulator(logic_sim):
    s = run("Vi i 0 0.8\nVr r 0 2.5\nVc c 0 PULSE(0 5 0 10n 10n 0.49u 1u)\nX1 i c r o SDMOD\n"
            ".tran 210u", "SDMOD")
    assert mean(s["v(o)"], 10e-6) / 5 == pytest.approx(0.8 / 2.5, abs=0.01)


@pytest.mark.parametrize("mode", [0, 1, 2, 3])
def test_spi_master(logic_sim, mode):
    """With MOSI at MISO it reads what it sent, in all four modes."""
    s = run(f"Vd d 0 0.6\nXm cs sck x x d v SPIMASTER Bits=16 Mode={mode} Word=0xA000 F=5Meg Every=5u "
            "Start=0.1u\n"
            ".tran 10u".replace("0xA000", str(0xA000)), "SPIMASTER")
    assert at(s["v(v)"], 4.5e-6) == pytest.approx(0.6, abs=1.3e-4)
    assert at(s["v(sck)"], 4.5e-6) == pytest.approx(3.3 if mode > 1 else 0, abs=0.01)
    assert len(crossings(s["v(sck)"], 1.6)) == 32
