"""Values as text: 1234.5, "V" -> "1.235 kV".

Copied from SimpleLog (simplelog_core.py, commit ef208a2),
Copyright (C) the SimpleLog authors, GPL-3.0. Changes: femto,
"u" as in a netlist instead of "µ", and labels with one prefix for an axis.
"""

import re

import numpy as np

_PREFIXES = [(1e9, "G"), (1e6, "M"), (1e3, "k"), (1.0, ""), (1e-3, "m"), (1e-6, "u"),
             (1e-9, "n"), (1e-12, "p"), (1e-15, "f")]


def si(value, unit="", digits=4):
    """1234.5, 'V' -> '1.235 kV'."""
    if value is None or not np.isfinite(value):
        return "—"
    a = abs(value)
    if a == 0:
        return f"0 {unit}".strip()
    for f, p in _PREFIXES:
        if a >= f * 0.9995:
            return f"{value / f:.{digits}g} {p}{unit}".strip()
    return f"{value:.{digits}g} {unit}".strip()


def axis_formatter(largest, step, unit):
    """Label function for an axis: one prefix for all of its numbers, which reach ``largest``
    and are multiples of ``step``. 0.5, 1 -> "0.5 V", "1.0 V"."""
    factor, prefix = next(((f, p) for f, p in _PREFIXES if largest >= f * 0.9995), (0, ""))
    if not factor:
        return lambda v: f"{v:.4g} {unit}" if v else f"0 {unit}"
    part = step / factor
    digits = next((d for d in range(12) if abs(round(part, d) - part) <= 2e-4 * part), 12)

    def label(v):
        text = f"{v / factor:.{digits}f}"
        return f"{text if float(text) else 0} {prefix}{unit}"
    return label


def fmt_span(sec):
    """10 ms, 2 s, 5 min … for time/div (3 digits: a selection zoom is not a round step)."""
    if sec >= 3600 * 0.9995:
        return f"{sec / 3600:.3g} h"
    if sec >= 60 * 0.9995:
        return f"{sec / 60:.3g} min"
    return si(sec, "s", 3)


_SI = {"f": 1e-15, "p": 1e-12, "n": 1e-9, "u": 1e-6, "µ": 1e-6, "μ": 1e-6, "m": 1e-3, "": 1.0,
       "k": 1e3, "K": 1e3, "M": 1e6, "Meg": 1e6, "meg": 1e6, "G": 1e9, "T": 1e12}


def si_number(text: str, unit: str) -> float:
    """What ``si`` writes, back as a number: "2.5 MHz" is 2.5e6, unlike in a netlist."""
    text = text.strip().replace(",", ".").replace("−", "-")
    text = text.removesuffix(unit).strip() if unit else text
    match = re.fullmatch(r"([-+]?(?:\d+\.?\d*|\.\d+)(?:[eE][-+]?\d+)?)\s*([a-zA-Zµμ]*)", text)
    if not match or match[2] not in _SI:
        raise ValueError(text)
    return float(match[1]) * _SI[match[2]]
