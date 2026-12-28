"""Measurements and the drawing helpers, without a window."""

import math

import numpy as np
import pytest

from simplespice.measure import compute, cut
from simplespice.scope import (
    envelope,
    log_ticks,
    phase,
    scaled,
    ticks,
    user_ticks,
    value_at,
)
from simplespice.simulate import Signal
from simplespice.spectrum import WINDOWS, spectrum
from simplespice.units import axis_formatter, si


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
    assert si(2.2e-6, "F") == "2.2 uF"


@pytest.mark.parametrize("largest, step, unit, value, text", [
    (3e-7, 1e-7, "s", 2e-7, "200 ns"), (5e-6, 5e-7, "s", 2e-6, "2.0 us"),
    (1, 0.25, "V", 0.5, "0.50 V"), (1, 0.25, "V", -1e-17, "0 V"), (12e3, 2e3, "Hz", 4e3, "4 kHz"),
    (3e6, 5e5, "Hz", 5e5, "0.5 MHz"), (2e9, 1e9, "Hz", 1e9, "1 GHz"),
    (4e-12, 1e-12, "A", 3e-12, "3 pA"),
    (0.02, 0.0025, "A", 0.0075, "7.5 mA"), (5.0003, 1e-4, "V", 5.0002, "5.0002 V"),
    (1, 1 / 3, "V", 2 / 3, "0.6667 V"), (120, 20, "s", 100, "100 s"), (0, 1, "V", 0, "0 V")])
def test_one_prefix_for_an_axis(largest, step, unit, value, text):
    assert axis_formatter(largest, step, unit)(value) == text


def test_ticks_of_the_user():
    assert user_ticks(-1, 5, 2, 9) == ([0, 2, 4], [])
    assert user_ticks(0, 10, 1, 5) == ([0, 2, 4, 6, 8, 10], [1, 3, 5, 7, 9])
    assert user_ticks(0, 1, 0.3, 9)[0] == pytest.approx([0, 0.3, 0.6, 0.9])
    assert user_ticks(1, 5, 5, 9) is None
    labels, lines = user_ticks(0, 1, 1e-9, 6)   # after zooming far out
    assert 2 <= len(labels) <= 7 and not lines


def test_logarithmic_ticks():
    assert log_ticks(1, 1e6, 7)[0] == pytest.approx([10.0 ** n for n in range(7)])
    assert log_ticks(1, 1e6, 7)[1][:3] == [2, 3, 4]
    assert log_ticks(10, 1000, 8)[0] == [10, 20, 50, 100, 200, 500, 1000]
    assert log_ticks(1e-9, 1e9, 6)[0] == pytest.approx([1e-9, 1e-6, 1e-3, 1, 1e3, 1e6, 1e9])
    assert log_ticks(10, 30, 5)[0] == pytest.approx([10, 15, 20, 25, 30])


def test_scales():
    y = np.array([10, 1, 0, -10.0])
    assert scaled(y, "linear") is y
    assert scaled(y, "log")[:2] == pytest.approx([1, 0]) and np.isnan(scaled(y, "log")[2:]).all()
    assert scaled(y, "dB")[[0, 1, 3]] == pytest.approx([20, 0, 20]) and np.isnan(scaled(y, "dB")[2])


def test_phase_has_no_jumps():
    angle = np.linspace(0, -900, 200)
    assert phase(np.exp(1j * np.radians(angle))) == pytest.approx(angle)
    assert np.isnan(phase(np.array([1, 0, 1j]))[1])


def uneven(length, seed=2, count=4000):
    t = np.unique(np.r_[0, np.random.default_rng(seed).random(count), 1]) * length
    return t


@pytest.mark.parametrize("window", WINDOWS)
def test_spectrum_of_a_sine(window):
    t = uneven(20e-3)
    y = 2 + 3 * np.cos(2 * np.pi * 1000 * t - np.pi / 3) + 0.01 * np.cos(2 * np.pi * 5000 * t)
    s = spectrum(Signal("V(a)", "voltage", t, y), 0, 20e-3, window)
    at = {f: s.y[np.argmin(abs(s.t - f))] for f in (0, 1000, 5000, 3000)}
    assert at[0] == pytest.approx(2, rel=2e-3)
    assert abs(at[1000]) == pytest.approx(3, rel=2e-3)
    assert np.degrees(np.angle(at[1000])) == pytest.approx(-60, abs=0.5)
    assert abs(at[5000]) == pytest.approx(0.01, rel=0.1)
    assert abs(at[3000]) < 1e-3


def test_spectrum_of_a_square_wave_has_no_false_frequencies():
    """A point at every edge only: single values would give wrong frequencies."""
    edges = np.arange(1, 40) * 0.5e-3
    t = np.r_[0, np.repeat(edges, 2) + np.tile([0, 1e-8], 39), 20e-3]
    y = np.tile([1.0, 1, 0, 0], 20)
    s = spectrum(Signal("V(a)", "voltage", t, y), 0, 20e-3)
    n = np.round(s.t / 1000 * 20) / 20
    for harmonic in range(1, 100):
        size = abs(s.y[np.argmin(abs(n - harmonic))])
        assert size == pytest.approx(2 / np.pi / harmonic if harmonic % 2 else 0, abs=2e-4)
    assert abs(s.y[np.argmin(abs(s.t - 7500))]) < 1e-4


def test_spectrum_of_nothing():
    s = Signal("V(a)", "voltage", np.array([0, 1.0]), np.array([0, 1.0]))
    with pytest.raises(ValueError):
        spectrum(s, 2, 3)


def test_value_between_points_where_the_phase_turns():
    f = np.linspace(0, 10, 11)
    s = Signal("V(a)", "voltage", f, 2 * np.exp(-1j * np.radians(120) * f))
    assert abs(value_at(s, 4.5)) == pytest.approx(2)
    assert value_at(s, 4.5) == pytest.approx(-2)
    assert value_at(s, 10) == pytest.approx(s.y[10]) and value_at(s, 0) == pytest.approx(2)
