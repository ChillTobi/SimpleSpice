"""The settings for SPIMASTER in the descriptions of the converters are the right ones."""

import re

import pytest
from test_chips import at
from test_library import run

from simplespice.library import library, symbols
from simplespice.logic import number

PARTS = {p.id: p for p in library().parts.values() if "SPIMASTER: " in p.info}
ADCS = [p for p in PARTS.values() if "DOUT" in [pin.name for pin in symbols().get(p.symbol).pins]]
DACS = [p for p in PARTS.values() if p not in ADCS]


def pins(part):
    return [pin.name for pin in sorted(symbols().get(part.symbol).pins, key=lambda pin: pin.order)]


def settings(part):
    """The parameters, and the words for the inputs or outputs that the text names."""
    text = part.info.split("SPIMASTER: ")[1].split(". Supply")[0].split(". REF")[0]
    found = dict(re.findall(r"(\w+)=([\d.]+[a-zA-Z]*)", text.split(" for ")[0]))
    words = {0: int(found.get("Word", 0))}
    if several := re.search(r"(\d+) more for each", text):
        last = sum(name.startswith(("IN", "OUT")) for name in pins(part)) - 1
        words[last] = words[0] + last * int(several[1])
    for more, place in re.findall(r"(\d+) more for (?:IN|OUT)(\w)\b", text):
        words["ABCDEFGH".index(place) if place.isalpha() else int(place)] = words[0] + int(more)
    for word, place in re.findall(r"Word=(\d+) for OUT(\w)", text):
        words["ABCDEFGH".index(place)] = int(word)
    if "chooses the input" in part.info:
        last = sum(name.startswith("IN") for name in pins(part)) - 1
        words[last] = last * 2048
    found.pop("Word", None)
    return " ".join(f"{k}={v}" for k, v in found.items()), words


def supply(part):
    low, high = (float(v) for v in part.supply.split()[2:4])
    return 5 if low <= 5 <= high else 3


def circuit(part, nodes, word, parameters, vcc, data):
    """All pins by their names, the time from word to word and the length of a word. The words
    follow each other closely, unless the text asks for more time."""
    given = dict(p.split("=") for p in parameters.split())
    word_time = (int(given.get("Bits", 16)) + 3) / number(given.get("F", "1Meg"))
    if "Every" in given:
        every = number(given["Every"])
    else:
        # with LD low the output follows each bit, and has to settle before the next word
        every = word_time + (25e-6 if "LD" in pins(part) else 5e-6)
        parameters += f" Every={every}"
    known = {
        "CS": "cs",
        "CLK": "sck",
        "DIN": "mo",
        "DOUT": "so",
        "VCC": "vcc",
        "GND": "0",
        "LDAC": "0",
        "LD": "0",
        "CLR": "vcc",
    }
    nodes = {**known, **nodes}
    return (
        f"Vc vcc 0 {vcc}\nVd d 0 {data}\n"
        f"Xm cs sck mo so d val SPIMASTER {parameters} Word={word} VCC={vcc}\n"
        f"X1 {' '.join(nodes[name] for name in pins(part))} {part.value}\n"
    ), every, word_time


@pytest.mark.parametrize("part", ADCS, ids=lambda p: p.id)
def test_adc(logic_sim, part):
    """Every named input gets its own voltage, and VALUE shows that of the chosen one."""
    parameters, words = settings(part)
    vcc, names = supply(part), pins(part)
    ref = vcc if "REF" not in names else 2.5
    inputs = [n for n in names if re.fullmatch(r"IN\d*", n)] or ["IN+"]
    nodes = {n: f"i{k}" for k, n in enumerate(inputs)} | {"IN-": "0", "REF": "r"}
    for place, word in words.items():
        text, every, word_time = circuit(part, nodes, word, parameters, vcc, 0)
        end = 2e-6 + 3 * every + word_time      # after the fourth word
        shares = [0.3 + 0.5 * k / max(len(inputs) - 1, 1) for k in range(len(inputs))]
        text += f"Vr r 0 {ref}\n" + "".join(f"Vi{k} i{k} 0 {x * ref}\n" for k, x in enumerate(shares))
        s = run(f"{text}.tran {end + 1e-6}", part.value, "SPIMASTER")
        bits = float(re.search(r"(\d+) bits", part.info)[1])
        share = shares[place] / (2 if "minus IN-" in part.info else 1)
        if "VCC is VIO" not in part.info:
            assert at(s["v(val)"], end) == pytest.approx(share, abs=1.6 / 2**bits + 1e-4), place


@pytest.mark.parametrize("part", DACS, ids=lambda p: p.id)
def test_dac(logic_sim, part):
    """A number of 0.7 at every named output."""
    parameters, words = settings(part)
    vcc, names = supply(part), pins(part)
    ref = 1.5 if vcc == 5 else 1
    outs = [n for n in names if re.fullmatch(r"OUT[A-H]?|OUT1", n)]
    nodes = (
        {n: f"o{k}" for k, n in enumerate(outs)}
        | {n: "r" for n in names if n.startswith("REF")}
        | {"RFB": "f"}
    )
    formula = re.search(r"OUT = (-?)(?:(2) · )?(REF|[\d.]+ V) · number", part.info)
    full = ref if any(name.startswith("REF") for name in names) else vcc
    if formula and formula[3] != "REF":
        full = float(formula[3][:-2])
    if "REF is an output" in part.info:
        full = 2.5
    if "1 mV for each step" in part.info:
        full = 4.096
    full *= (2 if formula and formula[2] else 1) * (-1 if formula and formula[1] else 1)
    bits = int(re.search(r"(\d+) bits", part.info)[1])
    code = int(0.7 * 2**bits)
    for place, word in words.items():
        text, every, word_time = circuit(
            part, nodes, word, parameters, vcc, code / 2**bits + 0.2 / 2**bits
        )
        end = 2e-6 + 2 * every + word_time + 20e-6      # after the third word; it has to settle
        if "REF is an output" not in part.info:
            text += f"Vr r 0 {ref}\n"
        text += "".join(f"R{k} o{k} 0 10Meg\n" for k in range(len(outs)))
        out = f"v(o{place})"
        if "RFB" in names:
            text, out = text + "E1 f 0 0 o0 1e5\nCf f o0 1p\n", "v(f)"
        s = run(f"{text}.tran {end + 1e-6}", part.value, "SPIMASTER")
        wanted = (code / 2**bits + 0.5) % 1 if "has a sign" in part.info else code / 2**bits
        assert at(s[out], end) == pytest.approx(
            wanted * full, abs=abs(full) / 2**bits + 2e-3
        ), place
