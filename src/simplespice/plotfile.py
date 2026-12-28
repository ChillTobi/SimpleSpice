"""The settings of the plot, in a small file next to the circuit: amp.asc -> amp.asc.plot.json.

They are not in the drawing itself, so that LTspice can still read it.
"""

from __future__ import annotations

import json
from pathlib import Path

VERSION = 1


def plot_file(circuit: str) -> Path:
    return Path(circuit + ".plot.json")


def load(circuit: str) -> dict | None:
    """None if there is no such file. ValueError or OSError if it cannot be read."""
    path = plot_file(circuit)
    if not path.is_file():
        return None
    state = json.loads(path.read_text(encoding="utf-8"))
    if not isinstance(state, dict) or state.get("version") != VERSION:
        raise ValueError("unknown format")
    return state


def save(circuit: str, state: dict) -> None:
    text = json.dumps(state, indent=1, ensure_ascii=False)
    plot_file(circuit).write_text(text + "\n", encoding="utf-8")


def plain(state: dict) -> dict:
    """As it is after writing and reading, to compare it."""
    return json.loads(json.dumps(state))


def positive(value: object) -> float:
    number = float(value)                       # type: ignore[arg-type]
    if not 0 < number < float("inf"):
        raise ValueError(f"no distance: {value}")
    return number


def interval(value: object) -> tuple[float, float]:
    low, high = (float(v) for v in value)       # type: ignore[attr-defined]
    if not low < high or high - low == float("inf"):
        raise ValueError(f"no range: {value}")
    return low, high
