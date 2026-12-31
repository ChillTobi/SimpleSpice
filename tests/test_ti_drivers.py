"""Reset chips and motor drivers of Texas Instruments."""

import re

import numpy as np
import pytest

from simplespice.library import library
from simplespice.simulate import simulate

PARTS = library().parts
RESET = [p.id for p in PARTS.values() if p.kind == "Reset chip" and p.id.startswith(
    ("TLV809", "TLV810", "LM809", "LM810", "TPS380", "TPS383", "TL7757"))]


def run(net, *models):
    result = simulate(f"t\n{net}\n{library().models_for(list(models))}\n.end")
    return {s.name.lower(): s for s in result.signals}


def at(signal, time):
    return float(np.interp(time, signal.t, signal.y))


@pytest.mark.parametrize("name", RESET)
def test_reset_chip(logic_sim, name):
    """VDD rises by 0.5 V per ms. The output is compared with VDD at each time."""
    part = PARTS[name]
    level = float(re.search(r"(?:low|high) below ([\d.]+) V", part.info)[1])
    pull = "R1 v r 10k\n" if "pull-up" in part.info else "R1 r 0 100k\n"
    s = run(f"V1 v 0 PWL(0 0 10m 5 20m 5 30m 0)\nX1 0 r v {name} Tdel=2m\n{pull}"
            ".tran 0 30m 0 10u", name)
    active = s["v(r)"].y > s["v(v)"].y / 2
    if "RESET is low" in part.info:
        active = ~active
    t = s["v(r)"].t
    middle = (t > 0.9 / 5 * 10e-3) & (t < 28.2e-3)          # below 0.9 V the output is not defined
    change = t[np.flatnonzero(np.diff(active.astype(int)) * middle[1:])]
    assert len(change) == 2
    assert change[0] == pytest.approx(level * 2e-3 + 2e-3, abs=0.15e-3)
    assert at(s["v(v)"], change[1]) == pytest.approx(level, abs=0.06)
    assert active[t < 28e-3][-1]


SUPPLY = {"DRV8838": 5, "DRV8835": 5, "DRV8210": 5, "DRV8212": 5, "DRV8220": 12, "DRV8874": 24,
          "DRV8231A": 24, "DRV8251A": 24, "DRV8872": 24}
NET = {"DRV8838": "v l b a l 0 o1 o2", "DRV8835": "v l a b 0 o1 o2", "DRV8210": "v a b 0 o1 o2",
       "DRV8212": "v a b 0 o1 o2", "DRV8220": "v a b 0 o1 o2", "DRV8874": "v l a b l r i 0 o1 o2",
       "DRV8231A": "v a b r i 0 o1 o2", "DRV8251A": "v a b r i 0 o1 o2", "DRV8872": "v a b s 0 o1 o2"}
EXTRA = "Vl l 0 3.3\nVr r 0 3.3\nRi i 0 100\nRs s 0 0.05\n"


@pytest.mark.parametrize("name", SUPPLY)
def test_motor_driver(logic_sim, name):
    """Forward, nothing, reverse and brake with a load of 1 A, and the resistance in all."""
    volts, ohms = SUPPLY[name], float(re.search(r"([\d.]+) Ω", PARTS[name].info)[1])
    a = "Va a 0 PWL(0 0 20u 0 20.1u 3 .5m 3 .5001m 0 1.5m 0 1.5001m 3)\n"
    b = "Vb b 0 PWL(0 0 1m 0 1.0001m 3)\n"
    if name == "DRV8838":               # a is EN and b is PH
        a = "Va a 0 PWL(0 0 20u 0 20.1u 3 .5m 3 .5001m 0 1m 0 1.0001m 3 1.5m 3 1.5001m 0)\n"
    s = run(f"V1 v 0 {volts}\n{EXTRA}X1 {NET[name]} {name}\n{a}{b}R1 o1 x {volts}\n"
            f"L1 x y {volts * 20}u\n"
            "Vm y o2 0\n.tran 0 2m 0 500n", name)
    amps = [at(s["i(vm)"], t) for t in (.48e-3, .95e-3, 1.45e-3, 1.95e-3)]
    extra = 0.05 if name == "DRV8872" else 0
    full = volts / (volts + ohms + extra)
    assert amps == pytest.approx([full, 0, -full, 0], abs=0.012)
    drop = at(s["v(v)"], .48e-3) - at(s["v(o1)"], .48e-3) + at(s["v(o2)"], .48e-3)
    assert drop / amps[0] - extra == pytest.approx(ohms, rel=0.12)


@pytest.mark.parametrize("name, gain, amps", [
    ("DRV8874", 0.45e-3, 2), ("DRV8231A", 1.5e-3, 1.5), ("DRV8251A", 1.575e-3, 1.5),
    ("DRV8872", None, 1.4)])
def test_current_limit(logic_sim, name, gain, amps):
    """IPROPI, or the voltage of the resistor at ISEN, limits the current."""
    extra = f"Vl l 0 3.3\nVr r 0 1.5\nRi i 0 {1.5 / (gain * amps) if gain else 1e3}\nRs s 0 0.25\n"
    s = run(f"V1 v 0 24\n{extra}X1 {NET[name]} {name}\nVa a 0 3.3\nVb b 0 0\nR1 o1 x 3\nL1 x y 1m\n"
            "Vm y o2 0\n.tran 0 1.5m 0 200n", name)
    late = s["i(vm)"].y[s["i(vm)"].t > 1e-3]
    assert late.max() == pytest.approx(amps, rel=0.06) and late.min() > 0.75 * amps
    if gain:
        t = s["i(vm)"].t[np.flatnonzero(s["i(vm)"].y > 0.6 * amps)[0]]
        assert at(s["v(i)"], t) * gain * amps / 1.5 == pytest.approx(gain * at(s["i(vm)"], t), rel=0.03)


@pytest.mark.parametrize("name, on, off", [("ULN2002A", 17, 7), ("ULN2004A", 8, 1), ("SN75468", 3, 0.8)])
def test_darlington_driver(logic_sim, name, on, off):
    for volts, low in ((on, True), (off, False)):
        s = run(f"V1 v 0 24\nV2 i 0 {volts}\nX1 i o v 0 {name}\nR1 v o 120\n.tran 1m", name)
        assert (s["v(o)"].y[-1] < 1.3) if low else (s["v(o)"].y[-1] > 23.5)


@pytest.mark.parametrize("name", ["TPIC6C595", "TPIC6A595", "TPIC6595"])
def test_power_shift_register(logic_sim, name):
    """One bit walks through, then its output switches a load to GND, and an inductor is clamped."""
    info = PARTS[name].info
    ohms = float(re.search(r"([\d.]+) Ω", info)[1])
    clamp = float(re.search(r"up to ([\d.]+) V", info)[1])
    outs = " ".join(f"d{k}" for k in range(8))
    loads = "".join(f"R{k} v d{k} 240\n" for k in range(7))
    s = run(f"V1 v 0 24\nV2 c 0 5\nVd ser 0 PULSE(5 0 1.5u 10n 10n 1 2)\n"
            "Vs clk 0 PULSE(0 5 1u 10n 10n 0.5u 1u)\nVr rck 0 PULSE(0 5 3.7u 10n 10n 0.2u 1)\n"
            f"Vg g 0 PULSE(0 5 60u 10n 10n 1 2)\n{loads}L7 v d7 10m\n"
            f"X1 ser clk rck c g {outs} so c 0 {name}\n.tran 0 80u 0 50n", name)
    drop = at(s["v(d2)"], 50e-6)
    assert drop / ((24 - drop) / 240) == pytest.approx(ohms, rel=0.05)
    assert all(at(s[f"v(d{k})"], 50e-6) > 23.9 for k in (0, 1, 3, 4))
    assert at(s["v(d2)"], 75e-6) > 23.9
    s = run(f"V1 v 0 24\nV2 c 0 5\nVs clk 0 PULSE(0 5 1u 10n 10n 0.5u 1u)\n"
            f"Vr rck 0 PULSE(0 5 9.7u 10n 10n 0.2u 1)\nVg g 0 PULSE(0 5 60u 10n 10n 1 2)\n"
            f"L7 v d7 10m\nX1 c clk rck c g {outs} so c 0 {name}\n.tran 0 80u 0 50n", name)
    assert s["v(d7)"].y.max() == pytest.approx(clamp, abs=1.5)
