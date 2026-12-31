"""Load switches of Texas Instruments."""

import re

import numpy as np
import pytest

from simplespice.library import library
from simplespice.simulate import simulate

PARTS = library().parts
LOAD = [p for p in PARTS.values() if p.symbol in ("loadsw", "loadswn", "loadswb", "loadswc")]
PINS = {"loadsw": "v 0 on out", "loadswn": "v 0 on out", "loadswb": "v 0 on b out",
        "loadswc": "v 0 on b ct out"}


def run(net, *models):
    result = simulate(f"t\n{net}\n{library().models_for(list(models))}\n.end")
    return {s.name.lower(): s for s in result.signals}


def at(signal, time):
    return float(np.interp(time, signal.t, signal.y))


def first(signal, level, rising=True, after=0.0):
    high = (signal.y > level) == rising
    return signal.t[np.flatnonzero(high & (signal.t > after))[0]]


def number(pattern, text):
    return float(re.search(pattern, text)[1])


def rise(part):
    value, unit, volts = re.search(r"rises in ([\d.]+) (us|ms) at ([\d.]+) V", part.info).groups()
    return float(value) * {"us": 1e-6, "ms": 1e-3}[unit], float(volts)


@pytest.mark.parametrize("part", LOAD, ids=lambda p: p.id)
def test_load_switch(logic_sim, part):
    """The resistance, the rise time, and what empties the output afterwards."""
    time, volts = rise(part)
    ohms, amps = number(r"([\d.]+) mOhm", part.info) / 1e3, number(r"([\d.]+) A:", part.info)
    end, load = 4 * time, volts / min(amps, 1)
    low, high = (3, 0) if part.symbol == "loadswn" else (0, 3)
    s = run(f"V1 v 0 {volts}\nVb b 0 5\nVo on 0 PULSE({low} {high} {time / 2} 10n 10n "
            f"{end - time / 2} 1k)\n"
            f"Ct ct 0 1n\nRt ct 0 1T\nX1 {PINS[part.symbol]} {part.id}\nR1 out x {load}\n"
            f"S1 x 0 q 0 SW\nVq q 0 PULSE(5 0 {end * 0.98} 10n 10n 1 2)\n"
            ".model SW SW(Ron=1m Roff=1G Vt=2.5)\n"
            f"C1 out 0 {time / load / 100}\n.tran 0 {end * 1.5} 0 {time / 50}", part.id)
    out = s["v(out)"]
    assert at(out, time * 0.45) < 0.01 * volts
    assert first(out, 0.9 * volts) - first(out, 0.1 * volts) == pytest.approx(time, rel=0.08)
    assert (volts - at(out, end * 0.95)) / (volts / load) == pytest.approx(ohms, rel=0.1)
    left = at(out, end * 1.45)
    if match := re.search(r"off, ([\d.]+) Ω", part.info):
        tau = float(match[1]) * time / load / 100
        fell = first(out, volts / np.e, rising=False, after=end)
        assert fell - end == pytest.approx(tau, rel=0.15, abs=time / 20)
    else:
        assert left > 0.9 * volts


@pytest.mark.parametrize("name", ["TPS22965", "TPS22969"])
def test_load_switch_needs_vbias(logic_sim, name):
    part = PARTS[name]
    s = run(f"V1 v 0 1.2\nVb b 0 PULSE(0 5 1m 1u 1u 1 2)\nVo on 0 3\nRt ct 0 1T\n"
            f"X1 {PINS[part.symbol]} {name}\nR1 out 0 10\n.tran 0 5m 0 10u", name)
    assert at(s["v(out)"], 0.9e-3) < 0.01 and at(s["v(out)"], 4.9e-3) == pytest.approx(1.2, rel=0.01)


@pytest.mark.parametrize("part", [*LOAD, PARTS["TPS22918"]], ids=lambda p: p.id)
def test_load_switch_is_on_from_the_start(logic_sim, part):
    """With ON at its level before the simulation starts, the output is there at once."""
    low, high = map(float, part.supply.split()[2:])
    pins = PINS.get(part.symbol, "v 0 on ct out out")
    capacitor = "Ct ct 0 1n\n" if " ct " in pins else ""
    on = 0 if part.symbol == "loadswn" else 3
    for volts in (max(low, 1.2), high):
        s = run(f"V1 v 0 {volts}\nVb b 0 5\nVo on 0 {on}\n{capacitor}X1 {pins} {part.id}\n"
                "R1 out 0 50\nC1 out 0 1u\n.tran 0 100u", part.id)
        assert s["v(out)"].y.min() > 0.95 * volts and s["v(out)"].y.max() <= 1.001 * volts
