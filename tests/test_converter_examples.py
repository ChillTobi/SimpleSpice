"""The examples with ADCs, DACs and motor drivers show what their texts say."""

import json

import numpy as np
import pytest

from simplespice.app import EXAMPLES
from simplespice.schematic import Schematic
from simplespice.simulate import simulate


def at_times(signal, *times):
    found = np.interp(times, signal.t, signal.y)
    return found if len(times) > 1 else found[0]


def signals(name):
    """Also: no warnings, and the plot that comes with the example names signals that exist."""
    result = simulate(Schematic.parse((EXAMPLES / f"{name}.asc").read_text()).netlist().text)
    assert result.warnings == []
    found = {s.name: s for s in result.signals}
    state = json.loads((EXAMPLES / f"{name}.asc.plot.json").read_text())
    assert set(state["shown"]) <= set(found)
    assert sorted(s for v in state["plot"]["views"] for s in v["signals"]) == state["shown"]
    return found


def test_adc_four_inputs():
    s = signals("adc_four_inputs")
    for channel, volts in enumerate((1, 2, 4)):
        value = s[f"V(value) channel={channel}"]
        assert at_times(value, 30e-6) == pytest.approx(0.2, abs=1e-3)     # always input 0
        assert at_times(value, 50e-6, 110e-6) * 5 == pytest.approx(volts, abs=3e-3)
    sine = s["V(value) channel=3"]
    assert np.ptp(sine.y[(sine.t > 45e-6) & (sine.t < 110e-6)]) * 5 > 0.2


def test_dac_sine():
    s = signals("dac_sine")
    steps, out = s["V(steps)"], s["V(out)"]
    t = np.linspace(0.2e-3, 0.95e-3, 400)
    wanted = 2.5 + 2.25 * np.sin(2 * np.pi * 1e3 * t)
    assert np.interp(t, steps.t, steps.y) == pytest.approx(wanted, abs=0.6)
    assert np.std(np.diff(at_times(out, *t))) < 0.5 * np.std(np.diff(at_times(steps, *t)))
    assert out.y.max() == pytest.approx(4.75, abs=0.03)


def test_dac_sawtooth():
    out = signals("dac_sawtooth")["V(out)"]
    assert at_times(out, 256e-6) == pytest.approx(5, abs=0.06)
    assert at_times(out, 510e-6) == pytest.approx(9.96, abs=0.06)
    assert at_times(out, 530e-6) < 0.5


def test_motor_current_limit():
    s = signals("motor_current_limit")
    sense = s["V(isen)"]
    assert sense.y[sense.t < 8e-3].max() == pytest.approx(0.5, abs=0.06)
    assert at_times(s["V(rpm)"], 5e-3) < 3 < 4.7 < at_times(s["V(rpm)"], 30e-3)


def test_brushless_half_bridges():
    s = signals("brushless_half_bridges")
    assert at_times(s["V(rpm)"], 24.9e-3) == pytest.approx(3.43, abs=0.15)
    supply = s["I(V1)"]
    assert -supply.y.min() == pytest.approx(3.1, abs=0.5)
    for hall in "123":
        assert np.ptp(s[f"V(h{hall})"].y) > 4


def test_strong_motor():
    s = signals("strong_motor_bts7960")
    rpm = s["V(rpm)"]
    assert rpm.y.max() == pytest.approx(8.1, abs=0.3) and at_times(rpm, 109e-3) < 6.5
    # 1 V is 18 A
    assert at_times(s["V(is)"], 70e-3) * 18 == pytest.approx(-at_times(s["I(V1)"], 70e-3), rel=0.05)


def test_stepper_microsteps():
    s = signals("stepper_microsteps")
    shaking = {}
    for micro in (1, 8):
        pos = s[f"V(pos) micro={micro}"]
        assert at_times(pos, 44.9e-3) == pytest.approx(9, abs=0.4)
        shaking[micro] = -np.minimum(np.diff(at_times(pos, *np.linspace(0, 40e-3, 400))), 0).sum()
    assert shaking[8] < 0.1 * shaking[1]
