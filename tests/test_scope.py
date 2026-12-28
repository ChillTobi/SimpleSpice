"""Measurements and the drawing helpers, without a window."""

import math

import numpy as np
import pytest

from simplespice.measure import compute, cut
from simplespice.scope import envelope, ticks, value_at
from simplespice.simulate import Signal
from simplespice.units import si, time_formatter


def test_measurements_do_not_depend_on_the_time_steps():
    """A simulator uses many points at the edges, so averaging points is wrong."""
    rng = np.random.default_rng(1)
    t = np.unique(np.r_[0, rng.random(3000) ** 3, 1]) * 10
    values = compute(t, 1 + 2 * np.sin(2 * math.pi * t))
    assert values["mean"] == pytest.approx(1, abs=1e-2)
    assert values["rms"] == pytest.approx(math.sqrt(1 + 2), rel=1e-2)
    assert values["freq"] == pytest.approx(1, rel=1e-3)


def test_measurements_of_a_logic_signal():
    t = np.array([0, 1, 2, 5, 6, 9, 10.0])
    values = compute(*cut(t, np.array([0, 1, 0, 1, 0, 1, 0.0]), 0, 10, held=True), held=True)
    assert values["freq"] == pytest.approx(0.25)
    assert values["duty"] == pytest.approx(0.25)
    assert values["mean"] == pytest.approx(0.3)


def test_cut_interpolates_the_ends():
    t, y = cut(np.array([0, 10.0]), np.array([0, 10.0]), 2.5, 7.5)
    assert (list(t), list(y)) == ([2.5, 7.5], [2.5, 7.5])


def test_envelope_keeps_extremes_and_is_small():
    x = np.linspace(0, 800, 200_000)
    y = np.sin(x)
    y[123_456] = 50                     # a single glitch must stay visible
    px, py = envelope(x, y, 800)
    assert len(px) <= 4 * 801
    assert py.max() == 50
    assert (np.diff(px) >= 0).all()
    assert (px[0], px[-1], py[-1]) == (x[0], x[-1], y[-1])


def test_value_at():
    t = np.array([0, 1, 2.0])
    assert value_at(Signal("a", "logic", t, np.array([0, 1, 0.0])), 1.9) == 1
    assert value_at(Signal("V(a)", "voltage", t, np.array([0, 1, 0.0])), 1.5) == 0.5


@pytest.mark.parametrize("low, high", [(0, 5), (-0.3, 12.7), (1e-9, 3e-9), (-1e6, 1e6)])
def test_ticks(low, high):
    values, step = ticks(low, high, 8)
    assert 2 <= len(values) <= 9
    assert values[0] >= low - 1e-9 * step and values[-1] <= high + 1e-9 * step


def test_text():
    assert si(4700, "Hz") == "4.7 kHz"
    assert time_formatter(3e-7, 1e-7)(2e-7) == "0.2 µs"
    assert time_formatter(5e-8, 1e-8)(2e-8) == "20 ns"
