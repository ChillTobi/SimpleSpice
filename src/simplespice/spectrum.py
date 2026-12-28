"""The spectrum of a simulated signal (FFT)."""

from __future__ import annotations

import numpy as np

from .measure import cut
from .simulate import Signal

# {title: factors of the cosines}
WINDOWS = {
    "Hann": (0.5, 0.5),
    "Blackman-Harris": (0.35875, 0.48829, 0.14128, 0.01168),
    "Flat top": (0.21557895, 0.41663158, 0.277263158, 0.083578947, 0.006947368),
    "None": (1.0,),
}
FEWEST, MOST = 2 ** 14, 2 ** 19


def averages(t: np.ndarray, y: np.ndarray, count: int) -> np.ndarray:
    """The means of a line through points in ``count`` equal parts of its time.

    The time steps of a simulation differ, but an FFT needs equal ones. Taking single values
    would turn every edge between them into false frequencies.
    """
    area = np.r_[0.0, np.cumsum(np.diff(t) * (y[1:] + y[:-1]) / 2)]
    grid = np.linspace(t[0], t[-1], count + 1)
    k = np.clip(np.searchsorted(t, grid, side="right") - 1, 0, len(t) - 2)
    d = grid - t[k]
    slope = (y[k + 1] - y[k]) / (t[k + 1] - t[k])
    return np.diff(area[k] + y[k] * d + slope * d * d / 2) * count / (t[-1] - t[0])


def spectrum(signal: Signal, t0: float, t1: float, window: str = "Hann") -> Signal:
    """The complex amplitudes of the signal between two times: a sine of 1 V is 1 V."""
    t, y = cut(signal.t, signal.y, t0, t1)
    keep = np.r_[True, np.diff(t) > 0] if len(t) else np.empty(0, bool)
    t, y = t[keep], y[keep]
    if len(t) < 2:
        raise ValueError("There is no signal in this time.")
    count = min(MOST, max(FEWEST, 2 ** int(np.ceil(np.log2(8 * len(t))))))
    phase = 2 * np.pi * np.arange(count) / count
    shape = sum((-1) ** k * a * np.cos(k * phase) for k, a in enumerate(WINDOWS[window]))
    lines = count // 4              # above, the equal time steps are no longer fine enough
    f = np.arange(lines) / (t[-1] - t[0])
    amplitude = np.fft.rfft(averages(t, y, count) * shape)[:lines] * 2 / shape.sum()
    amplitude[0] /= 2
    # what taking means did to the high frequencies, and to the phase
    middle = np.arange(lines) / count
    amplitude *= np.exp(-1j * np.pi * middle) / np.sinc(middle)
    return Signal(signal.name, signal.kind, f, amplitude)
