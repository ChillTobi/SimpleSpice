"""The common-mode chokes and transformers of Würth Elektronik, and those with any windings."""

import math

import pytest

from simplespice.library import KINDS, library
from simplespice.simulate import simulate

PARTS = [p for p in library().parts.values() if p.category == "Transformers and chokes"]
CHOKES = [p for p in PARTS if p.kind == "Common-mode choke" and p.id.startswith("WE_")]
SOLD = [p for p in PARTS if p.kind.startswith("Transformer ") and p.id.startswith("WE_")]
GENERIC = [p for p in PARTS if p.id.startswith("XFMR_")]
GROUP = 50


def groups(parts):
    return [pytest.param(parts[i:i + GROUP], id=str(i)) for i in range(0, len(parts), GROUP)]


def run(lines, parts, commands):
    result = simulate("t\n" + "\n".join(lines) + "\n" + library().models_for({p.value for p in parts})
                      + f"\n{commands}\n.end")
    return {s.name.lower(): s.y for s in result.signals}


def pins(part):
    return list(KINDS[part.kind].pins)


def test_how_many():
    assert len(CHOKES) > 300 and len(SOLD) > 400 and len(GENERIC) > 20
    assert all("Wurth" in p.info for p in CHOKES + SOLD)


@pytest.mark.parametrize("parts", groups(CHOKES))
def test_chokes(logic_sim, parts):
    """One winding alone has the inductance, both together the impedance at 100 MHz."""
    lines = []
    for i, p in enumerate(parts):
        lines += [f"I{i} 0 a{i} AC 1\nX{i} a{i} 0 b{i} c{i} {p.value}\nR{i} b{i} 0 1G\nRc{i} c{i} 0 1G",
                  f"Ic{i} 0 d{i} AC 1\nXc{i} d{i} 0 d{i} 0 {p.value}"]
    low, high = run(lines, parts, ".ac lin 1 1k 1k"), run(lines, parts, ".ac lin 1 100Meg 100Meg")
    for i, p in enumerate(parts):
        s = p.specs
        assert abs(low[f"v(a{i})"][0]) == pytest.approx(
            math.hypot(s["Rdc"], 2e3 * math.pi * s["Lnom"]), rel=0.03), p.id
        if "Z100" in s:
            assert abs(high[f"v(d{i})"][0]) == pytest.approx(s["Z100"], rel=0.05), p.id


def turns(part):
    """The turns in the description: {(first pin, last pin): turns}"""
    text = part.info.split("Turns: ")[1].split(". Pins")[0]
    return {tuple(t.split()[0].split("-")): float(t.split()[1]) for t in text.split(", ")}


@pytest.mark.parametrize("parts", groups(SOLD))
def test_transformers(logic_sim, parts):
    lines, shorted = [], []
    for i, p in enumerate(parts):
        names, end = pins(p), next(iter(turns(p)))[1]
        nodes = " ".join("0" if n == end else f"{n}_{i}" for n in names)
        lines.append(f"I{i} 0 P1_{i} AC 1\nX{i} {nodes} {p.value}")
        first = next(k for k in turns(p) if k[0] == "S1")
        lines[-1] += "".join(f"\nRn{n}_{i} {n}_{i} 0 1G" for n in names if n != end)
        shorted.append(f"{lines[-1]}\nRshort{i} S1_{i} {first[1]}_{i} 1u")
    free = run(lines, parts, ".ac lin 1 1k 1k")
    slow, fast = (run(shorted, parts, f".ac lin 1 {f} {f}") for f in ("10k", "100k"))
    for i, p in enumerate(parts):
        s, w = p.specs, 2e3 * math.pi
        z = free[f"v(p1_{i})"][0]
        wanted = math.hypot(s["Rpri"], w * (s["Lpri"] + s["Leak"]))
        assert abs(z) == pytest.approx(wanted, rel=0.03), p.id
        for (a, b), n in list(turns(p).items())[1:]:
            volts = free[f"v({a.lower()}_{i})"][0] - free[f"v({b.lower()}_{i})"][0]
            assert volts / (1j * w * s["Lpri"]) == pytest.approx(n, rel=0.03), (p.id, a, b)
        sense = "current-sense" in p.info
        z = (slow if sense else fast)[f"v(p1_{i})"][0]
        w *= 10 if sense else 100
        # the resistance of the short-circuited secondary lies in parallel with the primary
        through = (z.real - s["Rpri"]) ** 2 / (w * s["Lpri"])
        assert (z.imag - through) / w == pytest.approx(s["Leak"], rel=0.1), p.id


@pytest.mark.parametrize("part", GENERIC, ids=lambda p: p.id)
def test_every_winding_starts_at_its_first_pin(logic_sim, part):
    """All windings are in phase, taps lie in between."""
    names = pins(part)
    lines = [f"V1 P1 P2 SIN(0 1 100k)\nX1 {' '.join(names)} {part.value} {part.params}"]
    lines += [f"R{n} {n} 0 {'1' if n == 'P2' else '100Meg'}" for n in names]
    found = run(lines, [part], ".tran 0 12.5u 0 50n")
    volts = {n: found[f"v({n.lower()})"][-1] for n in names}
    assert volts["P1"] - volts["P2"] == pytest.approx(1, abs=0.01)
    code = part.id.split("_")[1]
    at, kind = 0, ""
    for c in code:
        if c in "PAS":
            kind = c
            continue
        coil = names[at:at + int(c) + 1]
        at += int(c) + 1
        for a, b in zip(coil, coil[1:]):
            wanted = 0.5 if kind == "A" else 1
            assert volts[a] - volts[b] == pytest.approx(wanted, rel=0.03), (a, b)
    assert at == len(names)
