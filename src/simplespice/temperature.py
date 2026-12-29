"""The results of several temperatures as curves over the temperature."""

from __future__ import annotations

import re

import numpy as np

from .measure import compute, cut
from .simulate import Result, Signal

_RUN = re.compile(r"(?:(.*) )?(-?[\d.]+(?:e[-+]?\d+)?)°C")       # "R=1k 85°C"


def run_temperature(run: str) -> float | None:
    match = _RUN.fullmatch(run)
    return float(match[2]) if match else None


def signal_and_values(signal: Signal) -> tuple[str, str]:
    """Its name, and the values of a parameter sweep it belongs to: ("V(out)", "R=1k")."""
    match = _RUN.fullmatch(signal.run)
    return signal.base, (match[1] or "") if match else signal.run


def over_temperature(result: Result) -> bool:
    """Is there a simulation over time with several temperatures?"""
    return not result.ac and len({run_temperature(run) for run in result.runs} - {None}) > 1


def temperature_curves(result: Result, value: str, t0: float, t1: float) -> list[Signal]:
    """One value of every signal between two times, over the temperature. value: "end" or a key
    of measure.compute. A logic signal always has its level at the end."""
    found: dict[tuple[str, str], list[tuple[float, float, Signal]]] = {}
    for signal in result.signals:
        temperature = run_temperature(signal.run)
        if temperature is None or not len(signal.t):
            continue
        held = signal.kind == "logic"
        _, y = part = cut(signal.t, signal.y, t0, t1, held)
        if not len(y):
            at = np.nan
        else:
            at = float(y[-1]) if held or value == "end" else compute(*part)[value]
        found.setdefault(signal_and_values(signal), []).append((temperature, at, signal))
    curves = []
    for (base, values), points in found.items():
        points.sort(key=lambda point: point[0])
        first = points[0][2]
        curves.append(Signal(f"{base} {values}".strip(), first.kind,
                             np.array([p[0] for p in points]), np.array([p[1] for p in points]),
                             base, values, first.math_unit))
    return curves
