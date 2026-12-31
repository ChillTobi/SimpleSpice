"""Sensors of Texas Instruments for temperature, magnetic fields and current."""

import re

import numpy as np
import pytest

from simplespice.library import library
from simplespice.simulate import simulate

PARTS = library().parts


def of(symbol, *start):
    return [p.id for p in PARTS.values() if p.symbol == symbol and p.id.startswith(start)]


def run(net, *models):
    result = simulate(f"t\n{net}\n{library().models_for(list(models))}\n.end")
    return {s.name.lower(): s for s in result.signals}


# value at -40, 25 and 100 °C from the tables of the datasheets, or from their formula
CMOS = (2.3177, 1.574, 0.675)
TABLE = {"LM20": CMOS, "LMT88": CMOS, "LMT89": CMOS, "TMP20": CMOS,
         "LMT84": (1.2474, 0.8981, 0.4766), "LMT85": (1.8847, 1.3649, 0.7376),
         "LMT87": (3.1604, 2.2986, 1.2588), "LMT70": (1.3010, 0.9692, 0.5739),
         "LM62": (None, 0.87, 2.04),
         "LMT90": (0.1, 0.75, 1.5), "LM45": (None, 0.25, 1), "TMP235": (0.1, 0.75, 1.5),
         "TMP236": (None, 0.8875, 2.35), "LM34": (None, 0.77, 2.12)}


@pytest.mark.parametrize("name", TABLE)
def test_temperature_sensor(logic_sim, name):
    for celsius, volts in zip((-40, 25, 100), TABLE[name], strict=True):
        if volts is not None:
            s = run(f"V1 v 0 5\nX1 v o 0 {name}\nR1 o 0 10Meg\n.temp {celsius}\n.tran 1m", name)
            assert s["v(o)"].y[-1] == pytest.approx(volts, abs=0.012)
    text = float(re.search(r"([\d.]+) V at 25 °C", PARTS[name].info)[1])
    assert text == pytest.approx(TABLE[name][1], abs=0.003)


@pytest.mark.parametrize("name", ["LM135", "LM235", "LM335"])
def test_lm335(logic_sim, name):
    for celsius, amps in ((-40, 1e-3), (25, 0.4e-3), (25, 5e-3), (100, 1e-3)):
        s = run(f"I1 0 o {amps}\nX1 o 0 a {name}\n.temp {celsius}\n.tran 1m", name)
        assert s["v(o)"].y[-1] == pytest.approx((celsius + 273.15) / 100, abs=0.005)


@pytest.mark.parametrize("name", of("hall", "DRV5056"))
def test_unipolar_hall_sensor(logic_sim, name):
    slope, field = map(float, re.search(r"and (\d+) mV more .* to (\d+) mT", PARTS[name].info).groups())
    for share in (0, 0.5, 0.95):
        s = run(f"V1 v 0 5\nX1 v o 0 {name} Field={share * field}\nR1 o 0 10k\n.tran 1m", name)
        assert s["v(o)"].y[-1] == pytest.approx(0.6 + share * field * slope / 1e3, abs=0.03)


@pytest.mark.parametrize("name", of("hallswitch", "DRV50", "TMAG5"))
def test_hall_switch(logic_sim, name):
    """Both thresholds, for the south pole and the north pole."""
    part = PARTS[name]
    found = re.search(r"low above ([\d.]+) mT, high again below (-?[\d.]+) mT", part.info)
    on, off = map(float, found.groups())
    both, driven = "both poles" in part.info, "driven both ways" in part.info
    volts = 3.3 if float(part.supply.split()[3]) < 6 else 12
    top = 1.6 * on
    s = run(f"V1 v 0 {volts}\nX1 v o 0 b {name}\nV2 b 0 PWL(0 0 10m {top} 30m {-top} 50m {top})\n"
            f"R1 {'0' if driven else 'v'} o 10k\n.tran 0 50m 0 10u", name)
    y = s["v(o)"]
    field, low = np.interp(y.t, [0, 0.01, 0.03, 0.05], [0, top, -top, top]), y.y < volts / 2
    change = np.flatnonzero(np.diff(low.astype(int)) * (y.t[1:] > 5e-4))
    got = [(bool(low[k + 1]), field[k]) for k in change]
    want = [(True, on), (False, off), (True, on)]
    if both:
        want = [(True, on), (False, off), (True, -on), (False, -off), (True, on)]
    assert [g[0] for g in got] == [w[0] for w in want]
    for g, w in zip(got, want, strict=True):
        assert g[1] == pytest.approx(w[1], abs=0.06 * top)
    assert y.y.max() > 0.9 * volts and y.y[low].min() < 0.3


@pytest.mark.parametrize("name", of("tmcs", "TMCS"))
def test_current_sensor(logic_sim, name):
    part = PARTS[name]
    slope = float(re.search(r"([\d.]+) mV more", part.info)[1]) / 1e3
    band = float(re.search(r"([\d.]+) kHz", part.info)[1]) * 1e3
    zero = {"half of VCC": 2.5, "a tenth of VCC": 0.5}.get(re.search(r": (.*) without", part.info)[1])
    zero = zero or float(re.search(r": ([\d.]+) V without", part.info)[1])
    step = 1.5 / slope
    s = run(f"V1 v 0 5\nX1 p n v o 0 {name}\nI1 0 p PULSE(0 {step} 5u 10n 10n 1 2)\nR1 n 0 1u\n"
            "R2 o 0 10k\n.tran 0 40u 0 50n", name)
    y = s["v(o)"]
    assert np.interp(4e-6, y.t, y.y) == pytest.approx(zero, abs=0.005)
    assert y.y[-1] == pytest.approx(zero + 1.5, abs=0.01)
    tau = y.t[np.flatnonzero(y.y > zero + 1.5 * (1 - 1 / np.e))[0]] - 5e-6
    assert tau == pytest.approx(1 / (2 * np.pi * band), rel=0.1)
    ohms = float(re.search(r"([\d.]+) mOhm", part.info)[1]) / 1e3
    assert s["v(p)"].y[-1] / step == pytest.approx(ohms, rel=0.01)
