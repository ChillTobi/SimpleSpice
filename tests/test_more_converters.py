"""The ADCs and DACs of more_converters.lib, read and written bit by bit."""

import pytest
from test_chips import at
from test_library import run


def wave(pin, points):
    return f"V{pin} {pin} 0 PWL({' '.join(f'{t:.10g} {v:g}' for t, v in points)})\n"


def bus(words, bits, clock, *, falling=False, gap=2e-6, high=5):
    """CS, CLK and DIN for these words, the highest bit first, and the times of the bits.

    The bits are taken at the rising edges of CLK, or with falling at the falling ones.
    """
    half, edge = 0.5 / clock, 5e-9
    cs, sck, din, times = [(0, high)], [(0, 0)], [(0, 0)], []
    t = 1e-6
    for word in words:
        cs += [(t, high), (t + edge, 0)]
        begin, t = t, t + 0.5 / clock + 50e-9
        row = []
        for k in range(bits):
            level = high if word >> (bits - 1 - k) & 1 else 0
            change = t if falling else max(t - half, begin) + 10e-9
            din += [(change, din[-1][1]), (change + edge, level)]
            sck += [(t, 0), (t + edge, high), (t + half, high), (t + half + edge, 0)]
            row.append(t - edge)
            t += 2 * half
        t += 50e-9
        cs += [(t, 0), (t + edge, high)]
        times.append((begin, row, t))
        t += gap
    return wave("cs", cs) + wave("sck", sck) + wave("din", din), times


def read(signal, row, high):
    return sum(2 ** (len(row) - 1 - k) * (at(signal, t) > high / 2) for k, t in enumerate(row))


def between(times, levels):
    """A source that changes its value in the middle of the gaps."""
    points = [(0, levels[0])]
    for (_, _, end), (begin, _, _), a, b in zip(times, times[1:], levels, levels[1:], strict=False):
        middle = (end + begin) / 2
        points += [(middle, a), (middle + 10e-9, b)]
    return points


def step(volts, full, bits):
    return 0.51 * full / 2**bits + 2e-5


# name, bits, falling edge with the highest bit, clock, supply
RAILS = [
    ("ADS7866", 12, 4, 3.4e6, 3),
    ("ADS7867", 10, 4, 3.4e6, 3),
    ("ADS7868", 8, 4, 3.4e6, 1.8),
    ("ADS7887", 10, 4, 10e6, 5),
    ("ADS7888", 8, 4, 10e6, 5),
    ("ADS7883", 12, 2, 20e6, 5),
    ("ADS7884", 10, 2, 20e6, 5),
    ("ADS7885", 8, 2, 20e6, 5),
    ("ADS7040", 8, 2, 10e6, 3),
    ("ADS7041", 10, 2, 10e6, 3),
    ("ADS7042", 12, 2, 10e6, 1.8),
    ("AD7466", 12, 4, 3.4e6, 1.8),
    ("AD7467", 10, 4, 3.4e6, 3),
    ("AD7468", 8, 4, 3.4e6, 3),
    ("AD7276", 12, 2, 20e6, 3),
    ("AD7277", 10, 2, 20e6, 3),
    ("AD7278", 8, 2, 20e6, 3),
    ("AD7910", 10, 4, 5e6, 5),
    ("AD7940", 14, 2, 2.5e6, 5),
]


@pytest.mark.parametrize("name, bits, msb, clock, vcc", RAILS)
def test_supply_as_reference(logic_sim, name, bits, msb, clock, vcc):
    lines, times = bus([0] * 3, msb + bits, clock, high=vcc)
    levels = [vcc * x for x in (0.062, 0.744, 0.4)]
    s = run(
        f"V1 vcc 0 {vcc}\n{lines}{wave('i', between(times, levels))}X1 i sck so cs vcc 0 {name}\n"
        f"Rl so 0 1Meg\n.tran {times[-1][2]}",
        name,
    )
    for (_, row, _), level in zip(times, levels, strict=True):
        assert read(s["v(so)"], row, vcc) * vcc / 2**bits == pytest.approx(
            level, abs=step(level, vcc, bits)
        )


# name, bits, falling edge with the highest bit, clock, a sign, one frame late
PAIRS = [
    ("ADS7826", 10, 3, 2e6, 0, 0),
    ("ADS7827", 8, 3, 2e6, 0, 0),
    ("ADS7829", 12, 3, 2e6, 0, 0),
    ("ADS7817", 12, 3, 2e6, 1, 0),
    ("MCP3001", 10, 3, 1e6, 0, 0),
    ("MCP3301", 13, 3, 1e6, 1, 0),
    ("LTC1285", 12, 3, 120e3, 0, 0),
    ("ADS8317", 16, 6, 4e6, 1, 0),
    ("ADS8321", 16, 6, 2e6, 1, 0),
    ("ADS8324", 14, 6, 1e6, 1, 0),
    ("TLC0831", 8, 2, 400e3, 0, 0),
    ("TLV0831", 8, 2, 400e3, 0, 0),
    ("TLC1549", 10, 0, 1e6, 0, 1),
    ("TLV1549", 10, 0, 1e6, 0, 1),
    *(
        (name, bits, 0, 10e6, 0, 1)
        for name, bits in (
            ("ADS8319", 16),
            ("ADS8339", 16),
            ("ADS8860", 16),
            ("ADS8862", 16),
            ("ADS8864", 16),
            ("ADS8866", 16),
            ("AD7942", 14),
            ("AD7946", 14),
            ("AD7685", 16),
            ("AD7686", 16),
            ("AD7980", 16),
            ("LTC1860", 12),
            ("LTC1864", 16),
            ("LTC1860L", 12),
            ("LTC1864L", 16),
        )
    ),
    *(
        (name, bits, 0, 10e6, 1, 1)
        for name, bits in (
            ("ADS8318", 16),
            ("ADS8867", 16),
            ("ADS8881", 18),
            ("ADS8887", 18),
            ("AD7687", 16),
            ("AD7688", 16),
            ("AD7693", 16),
            ("AD7690", 18),
            ("AD7691", 18),
            ("AD7982", 18),
            ("AD7984", 18),
        )
    ),
]


@pytest.mark.parametrize("name, bits, msb, clock, signed, late", PAIRS)
def test_reference_input(logic_sim, name, bits, msb, clock, signed, late):
    levels = [0.31, -1.27, 1.9, 1.0] if signed else [0.31, 1.77, 1.0, 1.9]
    # TLC1549: one clock more, the input is held at the tenth falling edge
    lines, times = bus([0] * 4, msb + bits, clock, gap=max(2e-6, 2 / clock))
    source = "i ref sck" if name.endswith("1549") else "i 0 ref sck"
    s = run(
        f"V1 vcc 0 5\nVr ref 0 2\n{lines}{wave('i', between(times, levels))}"
        f"X1 {source} so cs vcc 0 {name}\nRl so 0 1Meg\n.tran {times[-1][2]}",
        name,
    )
    for n in range(late, 4):
        code, level = read(s["v(so)"], times[n][1], 5), levels[n - late]
        if signed:
            code = 2 * (code - 2**bits * (code >> (bits - 1)))
        assert code * 2 / 2**bits == pytest.approx(level, abs=step(level, 4 if signed else 2, bits)), n


STARTED = [  # name, channels, bits, place of the highest bit, place of SGL, places and weights
    *((name, 2, 8, 4, 1, ((2, 1),)) for name in ("ADC0832", "TLC0832", "TLV0832")),
    *((name, 4, 8, 5, 1, ((2, 1), (3, 2))) for name in ("ADC0834", "TLC0834", "TLV0834")),
    *((name, 8, 8, 6, 1, ((2, 1), (3, 4), (4, 2))) for name in ("ADC0838", "TLC0838", "TLV0838")),
    ("MCP3002", 2, 10, 5, 1, ((2, 1),)),
    ("MCP3202", 2, 12, 5, 1, ((2, 1),)),
    ("MCP3004", 4, 10, 7, 1, ((3, 2), (4, 1))),
    ("MCP3204", 4, 12, 7, 1, ((3, 2), (4, 1))),
    ("ADS7841", 4, 12, 9, 5, ((1, 1), (2, 2))),
    ("ADS7844", 8, 12, 9, 5, ((1, 1), (2, 4), (3, 2))),
    ("ADS8341", 4, 16, 9, 5, ((1, 1), (2, 2))),
    ("ADS8344", 8, 16, 9, 5, ((1, 1), (2, 4), (3, 2))),
]


@pytest.mark.parametrize("name, count, bits, msb, single, places", STARTED)
def test_channels_after_a_start_bit(logic_sim, name, count, bits, msb, single, places):
    """Every channel against ground, and the last one against its neighbour."""
    frame = msb + bits

    def word(channel, alone=True):
        row = [0, single] if alone else [0]
        row += [place for place, weight in places if channel & weight]
        return sum(1 << (frame - 1 - place) for place in row)

    chosen = [0, count - 1, 1] + ([5, 2] if count == 8 else [])
    volts = [0.31 + 0.45 * k for k in range(count)]
    clock = 250e3 if bits == 8 else 1e6
    lines, times = bus([word(c) for c in chosen] + [word(count - 1, False)], frame, clock)
    reference = "" if count == 2 else "r "
    full = 5 if count == 2 else 4
    s = run(
        f"V1 vcc 0 5\nVr r 0 4\n{lines}"
        + "\n".join(f"Vi{k} i{k} 0 {v}" for k, v in enumerate(volts))
        + f"\nX1 {' '.join(f'i{k}' for k in range(count))} {reference}sck din so cs vcc 0 {name}\n"
        f"Rl so 0 1Meg\n.tran {times[-1][2]}",
        name,
    )
    for (_, row, _), level in zip(times, [volts[c] for c in chosen] + [0.45], strict=True):
        assert read(s["v(so)"], row, 5) % 2**bits * full / 2**bits == pytest.approx(
            level, abs=step(level, full, bits)
        )


FRAMES = [
    f"ADC{bits:02d}{count}S{speed}"
    for bits in (8, 10, 12)
    for count, speeds in (
        (2, ("021", "051", "101")),
        (4, ("021", "051", "101")),
        (8, ("022", "052", "102")),
    )
    for speed in speeds
    if (bits, count, speed) not in ((12, 2, "021"), (12, 8, "022"))
]


@pytest.mark.parametrize("name", FRAMES)
def test_channel_for_the_next_frame(logic_sim, name):
    bits, count = int(name[3:5]), int(name[5])
    chosen = [count - 1, 1, 0]
    lines, times = bus([c << 11 for c in chosen], 16, 3e6)
    volts = [0.31 + 0.45 * k for k in range(count)]
    s = run(
        f"V1 vcc 0 5\n{lines}"
        + "\n".join(f"Vi{k} i{k} 0 {v}" for k, v in enumerate(volts))
        + f"\nX1 {' '.join(f'i{k}' for k in range(count))} sck din so cs vcc 0 {name}\n"
        f"Rl so 0 1Meg\n.tran {times[-1][2]}",
        name,
    )
    for (_, row, _), channel in zip(times, [0, *chosen], strict=False):
        code = read(s["v(so)"], row, 5) >> (12 - bits)
        assert code * 5 / 2**bits == pytest.approx(volts[channel], abs=1.3 * step(0, 5, bits))


@pytest.mark.parametrize(
    "name, bits", [("TLC1542", 10), ("TLC1543", 10), ("TLV1543", 10), ("TLC2543", 12), ("TLV2543", 12)]
)
def test_result_of_the_frame_before(logic_sim, name, bits):
    """Channels 7, 2 and 10, and the test voltages: half of REF, 0 and REF."""
    chosen = [7, 2, 10, 11, 12, 13, 0]
    lines, times = bus([c << (bits - 4) for c in chosen], bits, 1e6)
    volts = [0.2 + 0.35 * k for k in range(11)] + [2, 0, 4]
    s = run(
        f"V1 vcc 0 5\nVr r 0 4\n{lines}"
        + "\n".join(f"Vi{k} i{k} 0 {v}" for k, v in enumerate(volts[:11]))
        + f"\nX1 {' '.join(f'i{k}' for k in range(11))} r sck din so cs vcc 0 {name}\n"
        f"Rl so 0 1Meg\n.tran {times[-1][2]}",
        name,
    )
    for (_, row, _), channel in zip(times[1:], chosen, strict=False):
        assert read(s["v(so)"], row, 5) * 4 / 2**bits == pytest.approx(
            volts[channel], abs=2 * step(0, 4, bits)
        )


def write(
    name, pins, words, bits, *, falling=True, extra="", outs=("out",), load="", gap=25e-6, clock=5e6
):
    """Sends the words and returns the outputs at the end of the gap after each of them."""
    lines, times = bus(words, bits, clock, falling=falling, gap=gap)
    s = run(
        f"V1 vcc 0 5\nVr r 0 2\n{extra}{lines}X1 {pins} {name}\n"
        + (load or "".join(f"R{o} {o} 0 10k\n" for o in outs))
        + f".tran {times[-1][2] + gap}",
        name,
    )
    return [[at(s[f"v({o})"], end + gap - 0.1e-6) for o in outs] for _, _, end in times]


SIMPLE = [  # name, bits, frame, lowest place of the number, full scale, REF, rising edges, word
    ("DAC8311", 14, 16, 0, 5, 0, 0, 0),
    ("DAC8411", 16, 24, 6, 5, 0, 0, 0),
    ("DAC7513", 12, 16, 0, 2, 1, 0, 0),
    ("DAC8501", 16, 24, 0, 2, 1, 0, 0),
    ("AD5601", 8, 16, 6, 5, 0, 0, 0),
    ("AD5611", 10, 16, 4, 5, 0, 0, 0),
    ("AD5621", 12, 16, 2, 5, 0, 0, 0),
    ("AD5641", 14, 16, 0, 5, 0, 0, 0),
    ("AD5662", 16, 24, 0, 2, 1, 0, 0),
    ("AD5620", 12, 16, 2, 5, 0, 0, 0),
    ("AD5640", 14, 16, 0, 5, 0, 0, 0),
    ("AD5660", 16, 24, 0, 5, 0, 0, 0),
    ("MCP4901", 8, 16, 4, 2, 1, 1, 0x3000),
    ("MCP4911", 10, 16, 2, 4, 1, 1, 0x1000),
    ("MCP4801", 8, 16, 4, 2.048, 0, 1, 0x3000),
    ("MCP4811", 10, 16, 2, 4.096, 0, 1, 0x1000),
    ("MCP4821", 12, 16, 0, 2.048, 0, 1, 0x3000),
    ("DAC8560", 16, 24, 0, 2.5, 2, 0, 0),
    *(
        (name, bits, 16, 12 - bits, 4, 1, 0, word)
        for name, bits, word in (
            ("TLV5606", 10, 0),
            ("TLV5616", 12, 0x4000),
            ("TLV5623", 8, 0),
            ("TLV5624", 8, 0x4000),
            ("TLV5636", 12, 0),
        )
    ),
    ("DAC8830", 16, 16, 0, 2, 1, 1, 0),
    ("DAC8832", 16, 16, 0, 2, 1, 1, 0),
    ("AD5541A", 16, 16, 0, 2, 1, 1, 0),
    ("AD5551", 14, 14, 0, 2, 1, 1, 0),
]


@pytest.mark.parametrize("name, bits, frame, low, full, ref, rising, word", SIMPLE)
def test_one_output(logic_sim, name, bits, frame, low, full, ref, rising, word):
    codes = [int(x * 2**bits) for x in (0.217, 0.873, 0.5)]
    pins = f"cs sck din vcc 0 {['', 'r ', 'f '][ref]}out"
    load = (
        "Rout out 0 1G\n" if name in ("DAC8830", "DAC8832", "AD5541A", "AD5551") else "Rout out 0 1Meg\n"
    )
    found = write(
        name, pins, [word | code << low for code in codes], frame, falling=not rising, load=load
    )
    for (volts,), code in zip(found, codes, strict=True):
        assert volts == pytest.approx(code * full / 2**bits, abs=max(0.3 * full / 2**bits, 3e-4))


def test_start_in_the_middle(logic_sim):
    for name, pins in (("DAC8832", "0 0 0 vcc 0 r out"), ("DAC8550", "vcc 0 0 vcc 0 r out")):
        s = run(f"V1 vcc 0 5\nVr r 0 2\nX1 {pins} {name}\nRl out 0 1G\n.tran 40u", name)
        if name == "DAC8550":
            assert at(s["v(out)"], 39e-6) == pytest.approx(1, abs=0.001)


def test_number_with_a_sign(logic_sim):
    found = write("DAC8550", "cs sck din vcc 0 r out", [0x0000, 0x4000, 0xC000, 0x8000], 24)
    assert [v for (v,) in found] == pytest.approx([1, 1.5, 0.5, 0], abs=5e-4)


@pytest.mark.parametrize(
    "name, bits, word",
    [
        ("DAC8411", 24, 0x7FFFFF),
        ("DAC8311", 16, 0x7FFF),
        ("DAC7513", 16, 0x1FFF),
        ("AD5621", 16, 0x7FFC),
        ("DAC8501", 24, 0x1FFFF),
        ("TLV5616", 16, 0x2FFF),
        ("DAC8560", 24, 0x1FFFF),
        ("DAC8550", 24, 0x17FFF),
        ("MCP4821", 16, 0x2FFF),
    ],
)
def test_output_switched_off(logic_sim, name, bits, word):
    """Nothing but the small load is left of a high output."""
    reference = (
        ""
        if name[:6] in ("DAC841", "DAC831", "AD5621", "MCP482")
        else "f "
        if name == "DAC8560"
        else "r "
    )
    first = {"MCP4821": 0x3FFF, "TLV5616": 0xFFF, "DAC8550": 0x7FFF}.get(
        name, 2 ** (bits - 2) - 1 if bits == 16 else 0xFFFF
    )
    if name == "DAC7513":
        first = 0xFFF
    if name == "DAC8411":
        first = 0x3FFFC0
    (high,), (low,) = write(
        name, f"cs sck din vcc 0 {reference}out", [first, word], bits, falling=name != "MCP4821"
    )
    assert high > 1.9 and low < 0.3


@pytest.mark.parametrize(
    "name", [f"DAC{bits:02d}{count}S085" for bits in (8, 10, 12) for count in (2, 4)]
)
def test_micropower(logic_sim, name):
    """Every output alone, then a stored number, all of them, and off."""
    bits, count = int(name[3:5]), int(name[5])
    outs = [f"o{k}" for k in range(count)]
    low = 12 - bits
    numbers = [2**bits // 8 * (k + 1) + 3 for k in range(count)]
    words = [k << 14 | 1 << 12 | code << low for k, code in enumerate(numbers)]
    words += [
        0 << 14 | 0 << 12 | (2**bits - 1) << low,
        1 << 14 | 1 << 12 | 5 << low,
        2 << 12 | 2 ** (bits - 1) << low,
        3 << 12,
    ]
    found = write(name, f"cs sck din vcc 0 r {' '.join(outs)}", words, 16, outs=outs)
    one, near = 2 / 2**bits, pytest.approx
    for k, code in enumerate(numbers):
        assert found[k][k] == near(code * one, abs=5e-4)
        assert found[k][k + 1 :] == near([0] * (count - 1 - k), abs=1e-3)
    assert found[count][0] == near(numbers[0] * one, abs=5e-4)  # only stored
    # the next word with an update brings out what was stored before
    assert found[count + 1][:2] == near([(2**bits - 1) * one, 5 * one], abs=1e-3)
    assert found[count + 2] == near([1] * count, abs=5e-4)
    assert max(found[count + 3]) < 0.1


@pytest.mark.parametrize("bits", [8, 10, 12])
def test_eight_outputs(logic_sim, bits):
    name, low, one = f"DAC{bits:02d}8S085", 12 - bits, 2 / 2**bits
    outs = [f"o{k}" for k in range(8)]
    half = 2 ** (bits - 1)
    words = [
        0 << 12 | half << low,
        5 << 12 | half << low,
        10 << 12 | 1 << 5,  # store, store, load F
        9 << 12,
        3 << 12 | 7 << low,
        12 << 12 | 2 * 3 << low,
        11 << 12 | half << low,
    ]
    found = write(name, f"cs sck din vcc 0 r r {' '.join(outs)}", words, 16, outs=outs)
    near = pytest.approx
    assert found[1] == near([0] * 8, abs=1e-3)
    assert found[2] == near([0] * 5 + [1, 0, 0], abs=1e-3)
    assert found[4] == near([0, 0, 0, 7 * one, 0, 1, 0, 0], abs=1e-3)
    assert found[5] == near([6 * one] * 8, abs=1e-3)
    assert found[6] == near([1] + [6 * one] * 7, abs=1e-3)


@pytest.mark.parametrize(
    "name, bits",
    [
        ("TLV5617A", 10),
        ("TLV5618A", 12),
        ("TLV5625", 8),
        ("TLC5618A", 12),
        ("TLV5626", 8),
        ("TLV5637", 10),
        ("TLV5638", 12),
    ],
)
def test_pair_with_buffer(logic_sim, name, bits):
    low, one = 12 - bits, 4 / 2**bits
    a, b, c = (int(x * 2**bits) for x in (0.3, 0.7, 0.45))
    # A, B, only the buffer, A together with the buffer
    words = [0x8000 | a << low, b << low, 0x5000 | c << low, 0xC000 | b << low]
    found = write(name, "cs sck din vcc 0 r oa ob", words, 16, outs=("oa", "ob"))
    wanted = [(a, 0), (a, b), (a, b), (b, c)]
    for volts, codes in zip(found, wanted, strict=True):
        assert volts == pytest.approx([code * one for code in codes], abs=1e-3)


@pytest.mark.parametrize("name", ["TLV5624", "TLV5636", "TLV5626", "TLV5637", "TLV5638"])
def test_inner_reference(logic_sim, name):
    """The control register makes REF an output with 1.024 V or 2.048 V."""
    outs = "ref out" if name in ("TLV5624", "TLV5636") else "ref out nc"
    words = [0x9001, 0x8800, 0x9002] if len(outs.split()) == 3 else [0x9001, 0x0800, 0x9002]
    found = write(
        name,
        f"cs sck din vcc 0 {outs}",
        words,
        16,
        outs=("ref", "out"),
        load="Ro out 0 10k\nCr ref 0 1n\n",
    )
    assert found[1] == pytest.approx([1.024, 1.024], abs=1e-3)
    assert found[2] == pytest.approx([2.048, 2.048], abs=1e-3)


def test_speed_of_the_tlv5616(logic_sim):
    for word, limits in ((0x0FFF, (8e-6, 12e-6)), (0x4FFF, (2e-6, 3.5e-6))):
        lines, times = bus([word], 16, 5e6, falling=True)
        s = run(
            f"V1 vcc 0 5\nVr r 0 2\n{lines}X1 cs sck din vcc 0 r out TLV5616\nRl out 0 1Meg\n.tran 20u",
            "TLV5616",
        )
        y = s["v(out)"]
        end = y.t[y.y < 3.9985][-1] - (times[0][2] - 0.15e-6)
        assert limits[0] < end < limits[1]


@pytest.mark.parametrize(
    "name, bits, inner",
    [
        ("MCP4902", 8, 0),
        ("MCP4912", 10, 0),
        ("MCP4922", 12, 0),
        ("MCP4802", 8, 1),
        ("MCP4812", 10, 1),
        ("MCP4822", 12, 1),
    ],
)
def test_two_outputs_and_ldac(logic_sim, name, bits, inner):
    low, full = 12 - bits, 2.048 if inner else 2
    a, b = int(0.3 * 2**bits), int(0.8 * 2**bits)
    words = [0x3000 | a << low, 0x9000 | b << low]
    ldac = "Vl ld 0 PWL(0 5 70u 5 70.01u 0)\n"
    refs = "" if inner else "r r "
    found = write(
        name,
        f"cs sck din ld vcc 0 {refs}oa ob",
        [*words, 0x2000],
        16,
        falling=False,
        extra=ldac,
        outs=("oa", "ob"),
    )
    assert found[1] == pytest.approx([0, 0], abs=0.01)
    found = write(
        name, f"cs sck din 0 vcc 0 {refs}oa ob", [*words, 0x2000], 16, falling=False, outs=("oa", "ob")
    )
    assert found[1] == pytest.approx([a * full / 2**bits, b * 2 * full / 2**bits], abs=1e-3)
    assert found[2][0] < 0.01  # A switched off
    assert found[2][1] == pytest.approx(b * 2 * full / 2**bits, abs=1e-3)


@pytest.mark.parametrize("name", ["DAC8532", "DAC8552"])
def test_two_precise_outputs(logic_sim, name):
    words = [0x10 << 16 | 0x4000, 0x04 << 16 | 0x8000, 0x30 << 16 | 0xC000, 0x25 << 16]
    found = write(name, "cs sck din vcc 0 r oa ob", words, 24, outs=("oa", "ob"))
    near = pytest.approx
    assert found[0] == near([0.5, 0], abs=1e-3)
    assert found[1] == near([0.5, 0], abs=1e-3)  # B only stored
    assert found[2] == near([1.5, 1], abs=1e-3)  # A stored, both loaded
    assert found[3][0] == near(1.5, abs=1e-3) and found[3][1] < 0.01


def test_dac8554(logic_sim):
    outs = [f"o{k}" for k in range(4)]
    words = [
        0x10 << 16 | 0x4000,
        0x16 << 16 | 0x8000,
        0x02 << 16 | 0xC000,
        0x24 << 16 | 0x2000,
        0x34 << 16 | 0x8000,
        0x13 << 16,
        0x50 << 16,
    ]
    found = write("DAC8554", f"cs sck din vcc 0 r {' '.join(outs)}", words, 24, outs=outs)
    for row, wanted in zip(
        found,
        (
            [0.5, 0, 0, 0],
            [0.5, 0, 0, 1],
            [0.5, 0, 0, 1],
            [0.5, 1.5, 0.25, 1],
            [1] * 4,
            [1, 0, 1, 1],
            [1, 0, 1, 1],
        ),
        strict=True,
    ):
        assert row == pytest.approx(wanted, abs=0.002)


def test_dac7552(logic_sim):
    words = [0x4000 | 1024, 0x2000 | 2048, 0x6000 | 3072, 0x8000 | 512, 0xC000 | 2048, 0x9000, 0xE000]
    found = write("DAC7552", "cs sck din vcc 0 r r oa ob", words, 16, outs=("oa", "ob"))
    for row, wanted in zip(
        found, ([0.5, 0], [0.5, 0], [1.5, 1], [1.5, 0.25], [1, 1], [1, 0], [1, 1]), strict=True
    ):
        assert row == pytest.approx(wanted, abs=0.002)


@pytest.mark.parametrize(
    "name, bits, low, word, falling",
    [
        ("AD5426", 8, 4, 0x1000, 1),
        ("AD5432", 10, 2, 0x1000, 1),
        ("AD5443", 12, 0, 0x1000, 1),
        ("DAC8801", 14, 0, 0, 0),
    ],
)
def test_multiplying(logic_sim, name, bits, low, word, falling):
    code = int(0.3 * 2**bits)
    lines, times = bus([word | code << low], 16, 5e6, falling=falling)
    s = run(
        f"V1 vcc 0 5\nVp p 0 15\nVn n 0 -15\nVr r 0 10\n{lines}X1 cs sck din vcc 0 r out m {name}\n"
        "X2 0 m p n out OPA192\nCf m out 10p\n.tran 20u",
        name,
        "OPA192",
    )
    assert at(s["v(out)"], 20e-6) == pytest.approx(-10 * code / 2**bits, abs=0.003)


@pytest.mark.parametrize("name, count", [("TLC5620", 4), ("TLV5620", 4), ("TLC5628", 8)])
def test_load_pin(logic_sim, name, count):
    bits = 11 if count == 4 else 12
    outs = [f"o{k}" for k in range(count)]
    refs = "r r r r" if count == 4 else "r r"
    words = [1 << 9 | 64, (count - 1) << 9 | 256 | 128]
    # LOAD falls after each word: the inverted chip select
    lines, times = bus(words, bits, 1e6, falling=True, gap=20e-6)
    load = [(0, 5)]
    for _, _, end in times:
        load += [(end, 5), (end + 1e-8, 0), (end + 1e-6, 0), (end + 1.01e-6, 5)]
    s = run(
        f"V1 vcc 0 5\nVr r 0 2\n{lines}{wave('ld', load)}X1 sck din ld 0 vcc 0 {refs} {' '.join(outs)} "
        f"{name}\n" + "".join(f"R{o} {o} 0 10k\n" for o in outs) + f".tran {times[-1][2] + 20e-6}",
        name,
    )
    final = [at(s[f"v({o})"], times[-1][2] + 19e-6) for o in outs]
    assert final == pytest.approx([0, 0.5] + [0] * (count - 3) + [2], abs=0.004)


@pytest.mark.parametrize("name", ["TLC7528", "TLC7628"])
def test_two_multiplying_dacs(logic_sim, name):
    """B7 and B5 for A, then the same pins with other numbers for B."""
    vcc = 5 if name == "TLC7528" else 12
    s = run(
        f"V1 vcc 0 {vcc}\nVp p 0 15\nVn n 0 -15\nVr r 0 10\nVb b 0 PULSE({vcc} 0 4u 10n 10n 10u)\n"
        f"Vs sel 0 PULSE(0 {vcc} 4.5u 10n 10n 10u)\n"
        f"Vw w 0 PWL(0 {vcc} 1u {vcc} 1.01u 0 3u 0 3.01u {vcc} "
        f"5u {vcc} 5.01u 0 7u 0 7.01u {vcc})\n"
        f"X1 0 0 0 0 0 b vcc b sel 0 w vcc 0 r oa ma r ob mb {name}\nX2 0 ma p n oa OPA192\n"
        "X3 0 mb p n ob OPA192\nCa ma oa 10p\nCb mb ob 10p\n.tran 12u",
        name,
        "OPA192",
    )
    assert at(s["v(oa)"], 11.9e-6) == pytest.approx(-224 / 25.6, abs=0.02)
    assert at(s["v(ob)"], 11.9e-6) == pytest.approx(-64 / 25.6, abs=0.02)


def test_dac7821(logic_sim):
    data = " ".join("b" if k in (0, 3, 11) else "0" for k in range(12))
    s = run(
        "V1 vcc 0 5\nVp p 0 15\nVn n 0 -15\nVr r 0 10\nVb b 0 PULSE(5 0 8u 10n 10n 20u)\n"
        f"Vc cs 0 PULSE(5 0 2u 10n 10n 2u)\nX1 {data} cs 0 vcc 0 r out m 0 DAC7821\n"
        "X2 0 m p n out OPA192\nCf m out 10p\n.tran 15u",
        "DAC7821",
        "OPA192",
    )
    assert at(s["v(out)"], 3.9e-6) == pytest.approx(0, abs=0.005)  # not before CS rises
    assert at(s["v(out)"], 14.9e-6) == pytest.approx(-10 * 2057 / 4096, abs=0.005)


def test_tlv5619(logic_sim):
    data = " ".join("vcc" if k in (1, 10) else "0" for k in range(12))
    s = run(
        "V1 vcc 0 5\nVr r 0 2\nVw w 0 PULSE(5 0 1u 10n 10n 1u)\nVl l 0 PULSE(5 0 5u 10n 10n 1u)\n"
        f"Vd pd 0 PWL(0 5 15u 5 15.01u 0)\n"
        f"X1 {data} 0 w l pd vcc 0 r out TLV5619\nRl out 0 10k\n.tran 20u",
        "TLV5619",
    )
    assert at(s["v(out)"], 4.9e-6) < 0.002
    assert at(s["v(out)"], 9e-6) == pytest.approx(4 * 1026 / 4096, abs=0.002)
    assert at(s["v(out)"], 20e-6) < 0.05


def test_dac0800(logic_sim):
    """Two outputs with opposite currents, 10 V and 5 kOhm make 2 mA."""
    s = run(
        "V1 vcc 0 15\nVe vee 0 -15\nVr r 0 10\nRr r rp 5k\nRm rm 0 5k\n"
        "Vb b 0 PULSE(0 5 2u 10n 10n 10u)\n"
        "X1 b b b b b b b b rp rm vcc vee 0 io ion DAC0800\nR1 io vcc 2k\nR2 ion vcc 2k\n.tran 4u",
        "DAC0800",
    )
    for time, a, b in ((1.9e-6, 0, 255), (3.9e-6, 255, 0)):
        assert at(s["v(io)"], time) == pytest.approx(15 - 4 * a / 256, abs=0.01)
        assert at(s["v(ion)"], time) == pytest.approx(15 - 4 * b / 256, abs=0.01)


EVERY = [
    *(r[0] for r in RAILS),
    *(r[0] for r in PAIRS),
    *(r[0] for r in STARTED),
    *FRAMES,
    *(r[0] for r in SIMPLE),
]


def test_no_name_twice():
    assert len(EVERY) == len(set(EVERY))
